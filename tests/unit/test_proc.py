"""proc.run and proc.pipe_chain against real `python -c` children (spec §5.2, §13, §17)."""

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from audioconvert import proc
from audioconvert.errors import ToolError

pytestmark = pytest.mark.unit

PY = sys.executable
MIB = 1 << 20

# Writes its own pid to argv[1], then waits far longer than any test timeout.
SLEEPER = "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(60)"
# Writes 200 kB to stderr first (more than a 64 kB pipe holds), then `argv[1]` MiB to stdout.
PRODUCER = (
    "import sys; e = sys.stderr.buffer; e.write(b'e' * 200_000); e.flush(); "
    "o = sys.stdout.buffer; [o.write(b'x' * (1 << 20)) for _ in range(int(sys.argv[1]))]; o.flush()"
)
# Reads stdin to EOF, prints how many bytes it saw, with 200 kB of stderr noise.
COUNTER = (
    "import sys; e = sys.stderr.buffer; e.write(b'f' * 200_000); e.flush(); n = 0\n"
    "while chunk := sys.stdin.buffer.read(1 << 20): n += len(chunk)\n"
    "sys.stdout.write(str(n))"
)
# Copies stdin to stdout.
ECHO = (
    "import sys\n"
    "while chunk := sys.stdin.buffer.read(1 << 20): sys.stdout.buffer.write(chunk)\n"
    "sys.stdout.buffer.flush()"
)


def _py(code: str, *argv: str) -> list[str]:
    return [PY, "-c", code, *argv]


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _read_pid(path: Path) -> int:
    return int(path.read_text())


# --- run ---


def test_run_captures_stdout_stderr_and_exit_code() -> None:
    code = "import sys; print('out'); print('err', file=sys.stderr)"
    result = proc.run(_py(code), timeout_s=30)

    assert result.returncode == 0
    assert result.stdout == b"out\n"
    assert result.stderr == b"err\n"
    assert result.stderr_text == "err\n"
    assert result.args[0] == PY


def test_run_pipes_input_to_stdin() -> None:
    code = "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read()[::-1])"
    assert proc.run(_py(code), input=b"abc", timeout_s=30).stdout == b"cba"


def test_run_without_input_gives_the_child_an_empty_stdin() -> None:
    # A child must never read the terminal (ffmpeg would eat it); /dev/null reads as EOF at once.
    result = proc.run(_py("import sys; print(len(sys.stdin.read()))"), timeout_s=10)
    assert result.stdout == b"0\n"


def test_run_passes_arguments_without_a_shell() -> None:
    hostile = "$(echo pwned); `id` | cat > /dev/null"
    result = proc.run(_py("import sys; print(sys.argv[1])", hostile), timeout_s=30)
    assert result.stdout.decode().strip() == hostile


def test_run_returns_large_output_on_both_streams_without_deadlock() -> None:
    code = (
        "import sys; sys.stdout.buffer.write(b'o' * (5 << 20)); "
        "sys.stderr.buffer.write(b'e' * (5 << 20))"
    )
    result = proc.run(_py(code), timeout_s=60)
    assert (len(result.stdout), len(result.stderr)) == (5 * MIB, 5 * MIB)


def test_run_nonzero_exit_raises_tool_error() -> None:
    code = "import sys; print('bad input', file=sys.stderr); sys.exit(3)"
    with pytest.raises(ToolError) as info:
        proc.run(_py(code), timeout_s=30)

    assert info.value.returncode == 3
    assert info.value.stderr_tail == "bad input\n"
    assert info.value.argv[0] == PY
    assert "exited with 3" in str(info.value)


def test_run_nonzero_exit_is_returned_when_check_is_false() -> None:
    result = proc.run(_py("import sys; sys.exit(7)"), timeout_s=30, check=False)
    assert result.returncode == 7


def test_run_keeps_only_the_last_two_kib_of_stderr() -> None:
    code = "import sys; sys.stderr.write('A' * 10_000 + 'B' * 2000 + 'END'); sys.exit(1)"
    with pytest.raises(ToolError) as info:
        proc.run(_py(code), timeout_s=30)

    tail = info.value.stderr_tail
    assert len(tail.encode()) == proc.STDERR_TAIL_BYTES == 2048
    assert tail.endswith("BBBEND")
    assert "A" in tail  # 2048 - 2003 bytes of the A run


def test_run_timeout_raises_and_kills_the_child(tmp_path: Path) -> None:
    pid_file = tmp_path / "pid"
    start = time.monotonic()
    with pytest.raises(ToolError) as info:
        proc.run(_py(SLEEPER, str(pid_file)), timeout_s=2.5, check=False)

    assert time.monotonic() - start < 10
    assert info.value.returncode is None
    assert "timed out after 2.5 s" in info.value.stderr_tail
    assert not _alive(_read_pid(pid_file))


def test_run_missing_binary_raises_tool_error() -> None:
    with pytest.raises(ToolError) as info:
        proc.run(["/nonexistent/definitely-not-a-tool", "-x"], timeout_s=5)

    assert info.value.returncode is None
    assert "could not start" in info.value.stderr_tail


# --- pipe_chain ---


def test_pipe_chain_connects_producer_stdout_to_consumer_stdin() -> None:
    producer = _py("import sys; sys.stdout.write('hello pipe'); print('p-err', file=sys.stderr)")
    consumer = _py("import sys; print(sys.stdin.read().upper()); print('c-err', file=sys.stderr)")
    first, second = proc.pipe_chain(producer, consumer, timeout_s=30)

    assert (first.returncode, second.returncode) == (0, 0)
    assert first.stdout == b""  # it went into the pipe
    assert first.stderr == b"p-err\n"
    assert second.stdout == b"HELLO PIPE\n"
    assert second.stderr == b"c-err\n"
    assert first.args[0] == second.args[0] == PY


def test_pipe_chain_moves_50_mib_without_deadlock() -> None:
    start = time.monotonic()
    first, second = proc.pipe_chain(
        _py(PRODUCER, "50"),
        _py(COUNTER),
        timeout_s=90,
    )

    assert second.stdout == str(50 * MIB).encode()
    assert (len(first.stderr), len(second.stderr)) == (200_000, 200_000)
    assert time.monotonic() - start < 60


def test_pipe_chain_drains_a_large_consumer_stdout() -> None:
    first, second = proc.pipe_chain(_py(PRODUCER, "20"), _py(ECHO), timeout_s=90)
    assert len(second.stdout) == 20 * MIB
    assert len(first.stderr) == 200_000


def test_pipe_chain_producer_failure_raises_its_tool_error() -> None:
    producer = _py("import sys; print('decode failed', file=sys.stderr); sys.exit(4)")
    with pytest.raises(ToolError) as info:
        proc.pipe_chain(producer, _py(COUNTER), timeout_s=30)

    assert info.value.returncode == 4
    assert info.value.stderr_tail == "decode failed\n"


def test_pipe_chain_consumer_failure_raises_its_tool_error() -> None:
    consumer = _py("import sys; print('encode failed', file=sys.stderr); sys.exit(5)")
    with pytest.raises(ToolError) as info:
        proc.pipe_chain(_py("print('x')"), consumer, timeout_s=30)

    assert info.value.returncode == 5
    assert info.value.stderr_tail == "encode failed\n"


def test_pipe_chain_consumer_dying_early_does_not_hang_and_is_blamed() -> None:
    # The parent must close its copy of the pipe, or this producer blocks until the timeout.
    consumer = _py("import sys; print('lame crashed', file=sys.stderr); sys.exit(3)")
    start = time.monotonic()
    with pytest.raises(ToolError) as info:
        proc.pipe_chain(_py(PRODUCER, "50"), consumer, timeout_s=60)

    assert time.monotonic() - start < 30
    assert info.value.returncode == 3
    assert info.value.stderr_tail == "lame crashed\n"


def test_pipe_chain_returns_both_results_when_check_is_false() -> None:
    producer = _py("import sys; sys.exit(2)")
    consumer = _py("import sys; sys.exit(6)")
    first, second = proc.pipe_chain(producer, consumer, timeout_s=30, check=False)

    assert (first.returncode, second.returncode) == (2, 6)


def test_pipe_chain_timeout_kills_both_children(tmp_path: Path) -> None:
    p_pid, c_pid = tmp_path / "producer.pid", tmp_path / "consumer.pid"
    start = time.monotonic()
    with pytest.raises(ToolError) as info:
        proc.pipe_chain(
            _py(SLEEPER, str(p_pid)),
            _py(SLEEPER, str(c_pid)),
            timeout_s=2.5,
        )

    assert time.monotonic() - start < 15
    assert info.value.returncode is None
    assert "timed out after 2.5 s" in info.value.stderr_tail
    assert not _alive(_read_pid(p_pid))
    assert not _alive(_read_pid(c_pid))


def test_pipe_chain_timeout_applies_to_the_whole_chain(tmp_path: Path) -> None:
    # A fast producer must not reset the clock for a slow consumer.
    c_pid = tmp_path / "consumer.pid"
    start = time.monotonic()
    with pytest.raises(ToolError):
        proc.pipe_chain(_py("print('x')"), _py(SLEEPER, str(c_pid)), timeout_s=2.5)

    assert time.monotonic() - start < 15
    assert not _alive(_read_pid(c_pid))


def test_pipe_chain_consumer_that_cannot_start_kills_the_producer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started: list[subprocess.Popen[bytes]] = []

    class RecordingPopen(subprocess.Popen[bytes]):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            started.append(self)

    monkeypatch.setattr(subprocess, "Popen", RecordingPopen)
    with pytest.raises(ToolError) as info:
        proc.pipe_chain(
            _py("import time; time.sleep(60)"),
            ["/nonexistent/definitely-not-a-tool"],
            timeout_s=30,
        )

    assert "could not start" in info.value.stderr_tail
    assert len(started) == 1  # only the producer ever existed
    assert started[0].returncode is not None  # killed and reaped, not left running


def test_pipe_chain_producer_that_cannot_start_raises() -> None:
    with pytest.raises(ToolError) as info:
        proc.pipe_chain(["/nonexistent/definitely-not-a-tool"], _py(COUNTER), timeout_s=30)

    assert info.value.returncode is None
    assert "could not start" in info.value.stderr_tail


# --- stream_stdout ---

WRITER = (
    "import sys; o = sys.stdout.buffer; [o.write(b'x' * int(n)) for n in sys.argv[1:]]; o.flush()"
)


def test_stream_stdout_yields_fixed_size_chunks_and_a_short_last_one() -> None:
    chunks = list(
        proc.stream_stdout(_py(WRITER, str(2 * MIB + 5000)), chunk_bytes=MIB, timeout_s=30)
    )

    assert [len(c) for c in chunks] == [MIB, MIB, 5000]


def test_stream_stdout_of_an_empty_output_yields_nothing() -> None:
    assert list(proc.stream_stdout(_py("pass"), chunk_bytes=1024, timeout_s=30)) == []


def test_stream_stdout_survives_stderr_noise_without_deadlock() -> None:
    chunks = list(proc.stream_stdout(_py(PRODUCER, "20"), chunk_bytes=MIB, timeout_s=60))

    assert sum(len(c) for c in chunks) == 20 * MIB


def test_stream_stdout_raises_after_the_output_when_the_child_fails() -> None:
    code = (
        "import sys; sys.stdout.buffer.write(b'x' * 100); sys.stdout.buffer.flush(); "
        "print('half done', file=sys.stderr); sys.exit(9)"
    )
    seen: list[bytes] = []

    with pytest.raises(ToolError) as info:
        for chunk in proc.stream_stdout(_py(code), chunk_bytes=1000, timeout_s=30):
            seen.append(chunk)

    assert seen == [b"x" * 100]
    assert info.value.returncode == 9
    assert info.value.stderr_tail == "half done\n"


def test_stream_stdout_timeout_kills_the_child(tmp_path: Path) -> None:
    pid_file = tmp_path / "pid"
    start = time.monotonic()
    with pytest.raises(ToolError) as info:
        list(proc.stream_stdout(_py(SLEEPER, str(pid_file)), chunk_bytes=1024, timeout_s=2.5))

    assert time.monotonic() - start < 15
    assert info.value.returncode is None
    assert "timed out after 2.5 s" in info.value.stderr_tail
    assert not _alive(_read_pid(pid_file))


def test_stream_stdout_abandoned_early_kills_the_child(tmp_path: Path) -> None:
    pid_file = tmp_path / "pid"
    code = (
        "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); "
        "sys.stdout.buffer.write(b'x' * 10); sys.stdout.buffer.flush(); time.sleep(60)"
    )
    stream = proc.stream_stdout(_py(code, str(pid_file)), chunk_bytes=10, timeout_s=60)

    assert next(stream) == b"x" * 10
    stream.close()

    assert not _alive(_read_pid(pid_file))


def test_stream_stdout_consumer_exception_kills_the_child(tmp_path: Path) -> None:
    pid_file = tmp_path / "pid"
    code = (
        "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); "
        "o = sys.stdout.buffer\nwhile True: o.write(b'x' * 65536); o.flush()"
    )

    with pytest.raises(RuntimeError, match="consumer failed"):
        for _ in proc.stream_stdout(_py(code, str(pid_file)), chunk_bytes=1024, timeout_s=60):
            raise RuntimeError("consumer failed")

    assert not _alive(_read_pid(pid_file))


def test_stream_stdout_missing_binary_raises_on_first_next() -> None:
    stream = proc.stream_stdout(["/nonexistent/definitely-not-a-tool"], chunk_bytes=10, timeout_s=5)

    with pytest.raises(ToolError) as info:
        next(stream)

    assert "could not start" in info.value.stderr_tail
