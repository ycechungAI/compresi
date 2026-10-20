"""The only module that calls subprocess (AGENTS §3 invariant 10, spec §5.2).

Rules for every call: no shell, a hard timeout, stdin is /dev/null unless bytes are piped in
(so ffmpeg can never read the terminal, AGENTS §8), and every failure is a `ToolError`.
"""

import contextlib
import signal
import subprocess
import threading
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import IO

from audioconvert.errors import ToolError

# Spec T1.3: a failing tool's error carries only the end of stderr, where the cause usually is.
STDERR_TAIL_BYTES = 2048

# After both children are gone their pipes hit EOF at once. This bound only matters when a
# grandchild inherited a pipe and keeps it open; the reader threads are daemons, so we move on.
_DRAIN_JOIN_TIMEOUT_S = 5.0


@dataclass(frozen=True, slots=True)
class ProcResult:
    args: tuple[str, ...]
    returncode: int
    stdout: bytes
    stderr: bytes

    @property
    def stderr_text(self) -> str:
        return self.stderr.decode("utf-8", errors="replace")


def _tail(data: bytes) -> str:
    return data[-STDERR_TAIL_BYTES:].decode("utf-8", errors="replace")


def run(
    args: Sequence[str],
    *,
    input: bytes | None = None,
    timeout_s: float,
    check: bool = True,
) -> ProcResult:
    """Run a child process to completion and capture its output.

    With `check=True` (default) a non-zero exit raises `ToolError`. A timeout or a binary that
    cannot be started raises `ToolError` whatever `check` says: there is no result to inspect.
    On timeout the child is killed and reaped before this returns.
    """
    argv = tuple(args)
    try:
        completed = subprocess.run(
            argv,
            input=input,
            stdin=None if input is not None else subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout_s,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        partial = exc.stderr if isinstance(exc.stderr, bytes) else b""
        raise ToolError(argv, None, _timeout_message(timeout_s, partial)) from None
    except OSError as exc:
        raise ToolError(argv, None, f"could not start: {exc}") from exc

    result = ProcResult(argv, completed.returncode, completed.stdout, completed.stderr)
    if check and result.returncode != 0:
        raise ToolError(argv, result.returncode, _tail(result.stderr))
    return result


def _timeout_message(timeout_s: float, stderr: bytes) -> str:
    message = f"timed out after {timeout_s:g} s"
    return f"{message}; stderr: {_tail(stderr)}" if stderr else message


class _Drain(threading.Thread):
    """Reads a pipe to EOF in the background, so a full pipe buffer can never stall a child."""

    def __init__(self, stream: IO[bytes]) -> None:
        super().__init__(daemon=True)
        self._stream = stream
        self.data = b""

    def run(self) -> None:
        # A closed stream after a kill just means we keep what was read so far (b"").
        with contextlib.suppress(OSError, ValueError):
            self.data = self._stream.read()


def _kill(*procs: subprocess.Popen[bytes] | None) -> None:
    for p in procs:
        if p is not None:
            p.kill()
    for p in procs:
        if p is not None:
            p.wait()


def _is_broken_pipe(result: ProcResult) -> bool:
    return result.returncode == -signal.SIGPIPE or b"Broken pipe" in result.stderr


def pipe_chain(
    producer_args: Sequence[str],
    consumer_args: Sequence[str],
    *,
    timeout_s: float,
    check: bool = True,
) -> tuple[ProcResult, ProcResult]:
    """Run `producer | consumer` and return both results (producer first).

    The producer's stdout feeds the consumer's stdin directly, so the audio never passes through
    Python. The consumer's stdout and both stderr streams are drained by threads, so neither
    child can block on a full pipe. `timeout_s` covers the whole chain; on timeout both children
    are killed and reaped. `producer.stdout` is empty in the result because it is the pipe.

    With `check=True` a non-zero exit of either child raises `ToolError` for the likelier root
    cause: the producer, unless it only died because the consumer closed the pipe first.
    """
    p_argv, c_argv = tuple(producer_args), tuple(consumer_args)
    producer: subprocess.Popen[bytes] | None = None
    consumer: subprocess.Popen[bytes] | None = None
    drains: list[_Drain] = []
    try:
        try:
            producer = subprocess.Popen(
                p_argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=False,
            )
        except OSError as exc:
            raise ToolError(p_argv, None, f"could not start: {exc}") from exc
        assert producer.stdout is not None and producer.stderr is not None
        producer_err = _Drain(producer.stderr)
        producer_err.start()
        drains.append(producer_err)

        try:
            consumer = subprocess.Popen(
                c_argv,
                stdin=producer.stdout,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=False,
            )
        except OSError as exc:
            producer.stdout.close()
            raise ToolError(c_argv, None, f"could not start: {exc}") from exc
        # The parent's copy must go, or the producer never sees the consumer exit (no SIGPIPE).
        producer.stdout.close()
        assert consumer.stdout is not None and consumer.stderr is not None
        consumer_out, consumer_err = _Drain(consumer.stdout), _Drain(consumer.stderr)
        for drain in (consumer_out, consumer_err):
            drain.start()
            drains.append(drain)

        deadline = time.monotonic() + timeout_s
        try:
            for child in (producer, consumer):
                child.wait(timeout=max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            _kill(producer, consumer)
            for drain in drains:
                drain.join(_DRAIN_JOIN_TIMEOUT_S)
            raise ToolError(
                (*p_argv, "|", *c_argv),
                None,
                _chain_timeout_message(
                    timeout_s, (p_argv, producer_err.data), (c_argv, consumer_err.data)
                ),
            ) from None
    except BaseException:
        # Ctrl-C, a failed spawn or anything else: never leave children running.
        _kill(producer, consumer)
        raise

    for drain in drains:
        drain.join(_DRAIN_JOIN_TIMEOUT_S)
    assert producer.returncode is not None and consumer.returncode is not None
    first = ProcResult(p_argv, producer.returncode, b"", producer_err.data)
    second = ProcResult(c_argv, consumer.returncode, consumer_out.data, consumer_err.data)

    if check and (first.returncode != 0 or second.returncode != 0):
        if first.returncode != 0 and not (second.returncode != 0 and _is_broken_pipe(first)):
            culprit = first
        else:
            culprit = second
        raise ToolError(culprit.args, culprit.returncode, _tail(culprit.stderr))
    return first, second


def stream_stdout(args: Sequence[str], *, chunk_bytes: int, timeout_s: float) -> Iterator[bytes]:
    """Yield a child's stdout in `chunk_bytes` pieces (the last may be shorter) as it is produced.

    For decoding a whole file without holding it in memory (spec §8.2). The child starts on the
    first `next()`. `timeout_s` is a wall-clock limit on the whole iteration, consumer time
    included, enforced by a watchdog that kills the child. A non-zero exit or a timeout raises
    `ToolError` when the output ends. Abandoning the generator (`close()`, an exception in the
    consumer, garbage collection) kills and reaps the child.
    """
    argv = tuple(args)
    try:
        child = subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
        )
    except OSError as exc:
        raise ToolError(argv, None, f"could not start: {exc}") from exc
    assert child.stdout is not None and child.stderr is not None
    stderr = _Drain(child.stderr)
    stderr.start()
    timed_out = threading.Event()

    def expire() -> None:
        timed_out.set()
        child.kill()

    watchdog = threading.Timer(timeout_s, expire)
    watchdog.daemon = True
    watchdog.start()
    try:
        while chunk := child.stdout.read(chunk_bytes):
            yield chunk
        child.wait()
        stderr.join(_DRAIN_JOIN_TIMEOUT_S)
        if child.returncode != 0:
            if timed_out.is_set():
                raise ToolError(argv, None, _timeout_message(timeout_s, stderr.data))
            raise ToolError(argv, child.returncode, _tail(stderr.data))
    finally:
        watchdog.cancel()
        _kill(child)  # no-op after a normal exit; stops the child if we are abandoned
        child.stdout.close()


def _chain_timeout_message(timeout_s: float, *stderrs: tuple[tuple[str, ...], bytes]) -> str:
    message = f"timed out after {timeout_s:g} s"
    for argv, data in stderrs:
        if data:
            message += f"; {argv[0].rsplit('/', 1)[-1]} stderr: {_tail(data)}"
    return message
