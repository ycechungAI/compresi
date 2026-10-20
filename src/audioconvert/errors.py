"""Exception hierarchy (spec §17).

Every module raises one of these. `pipeline.process_file` is the only place that turns them
into `Status.ERROR` (AGENTS §5). Each exception passes its constructor arguments to
`Exception.__init__`, so it survives pickling across the process pool.
"""

from collections.abc import Sequence


class AudioconvertError(Exception):
    """Base class for every error this program raises on purpose."""


class MissingToolError(AudioconvertError):
    """A required external tool or Python module is not installed."""


class ToolError(AudioconvertError):
    """An external program failed: non-zero exit, timeout, or failure to start.

    `returncode` is None when the program never produced an exit status (it timed out or could
    not be started); `stderr_tail` then says which. `argv` keeps the command for logs.
    """

    def __init__(self, args: Sequence[str], returncode: int | None, stderr_tail: str) -> None:
        argv = tuple(args)
        # BaseException.args must stay the constructor arguments so pickling works.
        super().__init__(argv, returncode, stderr_tail)
        self.argv = argv
        self.returncode = returncode
        self.stderr_tail = stderr_tail

    def __str__(self) -> str:
        name = self.argv[0].rsplit("/", 1)[-1] if self.argv else "<no command>"
        status = "failed" if self.returncode is None else f"exited with {self.returncode}"
        tail = self.stderr_tail.strip()
        return f"{name} {status}: {tail}" if tail else f"{name} {status}"


class ProbeError(AudioconvertError):
    """ffprobe could not describe the file. `reason` is the machine-readable skip reason.

    Reasons (spec §7.2): `probe_failed`, `no_audio_stream`, `no_duration`, `undecodable`.
    """

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(reason, detail)
        self.reason = reason
        self.detail = detail

    def __str__(self) -> str:
        return f"{self.reason}: {self.detail}" if self.detail else self.reason


class AlignmentError(AudioconvertError):
    """Excerpt alignment found no usable correlation peak (spec §8.4)."""


class ValidationError(AudioconvertError):
    """An output MP3 failed compatibility validation (spec §11)."""


class ClassifierError(AudioconvertError):
    """The music classifier is unusable or returned impossible output (spec §7.5)."""
