"""External tool discovery, version parsing and capability checks (spec §5.2, §17, §19).

Read-only: nothing is installed or written. Every subprocess call goes through `proc.run`.
"""

import importlib
import re
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from importlib import metadata

from audioconvert import proc
from audioconvert.errors import ToolError
from audioconvert.models import ToolCheck

# Version probes return instantly. The cap only stops a hung binary from hanging `doctor`.
PROBE_TIMEOUT_S = 10.0


@dataclass(frozen=True, slots=True)
class _ExternalTool:
    name: str
    required: bool
    version_argv: tuple[str, ...]  # argv after the binary path
    version_re: re.Pattern[str]  # group 1 is the version string
    missing_note: str  # what doctor says when the binary is not on PATH


_EXTERNAL_TOOLS: tuple[_ExternalTool, ...] = (
    _ExternalTool(
        name="ffmpeg",
        required=True,
        version_argv=("-nostdin", "-hide_banner", "-version"),
        version_re=re.compile(r"^ffmpeg version (\S+)", re.MULTILINE),
        missing_note="brew install ffmpeg",
    ),
    _ExternalTool(
        name="ffprobe",
        required=True,
        version_argv=("-version",),
        version_re=re.compile(r"^ffprobe version (\S+)", re.MULTILINE),
        missing_note="brew install ffmpeg (ffprobe ships with ffmpeg)",
    ),
    _ExternalTool(
        name="lame",
        required=True,
        version_argv=("--version",),
        # Real banner (4.0, Homebrew): "LAME 64bits version 4.0 (https://lame.sourceforge.io)";
        # older builds also print "LAME 3.100 64bits"
        version_re=re.compile(r"LAME\b.*?\b(\d+\.\d+(?:\.\d+)?)"),
        missing_note="brew install lame",
    ),
    _ExternalTool(
        name="mpg123",
        required=False,
        version_argv=("--version",),
        # Real banner (1.33.7): "mpg123 1.33.7"
        version_re=re.compile(r"^mpg123 (\d+(?:\.\d+)+)", re.MULTILINE),
        missing_note="brew install mpg123 (strongly recommended)",
    ),
    _ExternalTool(
        name="mp3val",
        required=False,
        version_argv=(),
        # Real output of bare `mp3val`: second line "Version 0.1.8." (trailing dot, not part of it)
        version_re=re.compile(r"^Version (\d+(?:\.\d+)+)", re.MULTILINE),
        missing_note="brew install mp3val (optional)",
    ),
    _ExternalTool(
        name="mp3packer",
        required=False,
        version_argv=(),
        version_re=re.compile(r"mp3packer\s+v?(\d+(?:\.\d+)+)", re.IGNORECASE),
        missing_note="optional, only the repack step needs it (spec §9.3)",
    ),
)

# (import name, distribution name for the version, required) — spec §19.
# Runtime deps are required; the `ml` and `predictor` extras are optional.
_PYTHON_MODULES: tuple[tuple[str, str, bool], ...] = (
    ("soxr", "soxr", True),
    ("mutagen", "mutagen", True),
    ("PIL", "pillow", True),
    ("visqol", "visqol-python", True),
    ("torch", "torch", False),
    ("transformers", "transformers", False),
    ("sklearn", "scikit-learn", False),
)

_SYNC_HINT = "run: uv sync --all-extras"


def is_supported_lame(version: str) -> bool:
    """spec §17, decision D-001: LAME 4.0.x is supported; anything else only warns."""
    return version == "4.0" or version.startswith("4.0.")


def missing_required(checks: Sequence[ToolCheck]) -> list[ToolCheck]:
    """Required rows that were not found. Any entry here means doctor exits 3."""
    return [check for check in checks if check.required and not check.found]


def _probe_output(argv: Sequence[str]) -> str | None:
    """stdout + stderr of a probe, or None if the binary could not run or hung."""
    try:
        # check=False: some tools print their banner and exit non-zero (mp3val with no arguments).
        result = proc.run(argv, timeout_s=PROBE_TIMEOUT_S, check=False)
    except ToolError:
        return None
    return (result.stdout + result.stderr).decode("utf-8", errors="replace")


def ffmpeg_has_soxr(ffmpeg_path: str) -> bool:
    """spec §19: libsoxr is preferred. Read from the build configuration; no filter is run."""
    output = _probe_output([ffmpeg_path, "-nostdin", "-hide_banner", "-buildconf"])
    return output is not None and "--enable-libsoxr" in output


def _check_external(tool: _ExternalTool) -> ToolCheck:
    path = shutil.which(tool.name)
    if path is None:
        return ToolCheck(tool.name, tool.required, False, None, f"not found; {tool.missing_note}")

    output = _probe_output([path, *tool.version_argv])
    match = tool.version_re.search(output) if output is not None else None
    version = match.group(1) if match else None

    if tool.name == "lame" and (version is None or not is_supported_lame(version)):
        # spec §17: warn and continue, do not abort.
        found_text = version if version is not None else "an unreadable version"
        return ToolCheck(
            tool.name,
            tool.required,
            True,
            version,
            f"warning: expected LAME 4.0.x (spec §17), found {found_text}",
            warn=True,
        )

    notes = "" if version is not None else "version not recognised"
    return ToolCheck(tool.name, tool.required, True, version, notes)


def find_tools() -> list[ToolCheck]:
    """Locate each external tool on PATH and parse its version (spec §17, §19)."""
    return [_check_external(tool) for tool in _EXTERNAL_TOOLS]


def check_libsoxr() -> ToolCheck:
    """Optional capability row: does ffmpeg have libsoxr compiled in (spec §19)?"""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        return ToolCheck("ffmpeg libsoxr", False, False, None, "ffmpeg not found")
    if ffmpeg_has_soxr(ffmpeg):
        return ToolCheck("ffmpeg libsoxr", False, True, None, "resampler preferred (spec §19)")
    return ToolCheck("ffmpeg libsoxr", False, False, None, "not compiled in; spec §19 prefers it")


def _dist_version(dist_name: str) -> str | None:
    try:
        return metadata.version(dist_name)
    except metadata.PackageNotFoundError:
        return None


def _check_module(import_name: str, dist_name: str, required: bool) -> ToolCheck:
    try:
        importlib.import_module(import_name)
    except ModuleNotFoundError:
        return ToolCheck(import_name, required, False, None, f"not installed; {_SYNC_HINT}")
    except Exception as exc:  # a broken native library can fail with more than ImportError
        detail = f"{type(exc).__name__}: {exc}"[:200]
        return ToolCheck(import_name, required, False, None, f"import failed: {detail}")
    return ToolCheck(import_name, required, True, _dist_version(dist_name), "")


def check_python_modules() -> list[ToolCheck]:
    """Import each Python dependency from spec §19 and report its version.

    Imports are dynamic so `doctor` can report a broken install instead of crashing on it.
    """
    return [_check_module(imp, dist, required) for imp, dist, required in _PYTHON_MODULES]


def check_environment() -> list[ToolCheck]:
    """Every row `doctor` prints, in display order: external tools, libsoxr, Python modules."""
    return [*find_tools(), check_libsoxr(), *check_python_modules()]
