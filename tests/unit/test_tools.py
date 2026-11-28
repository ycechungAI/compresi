"""Tool discovery, version parsing and capability checks (spec §17, §19). No real tools run."""

import pytest

from audioconvert import proc, tools
from audioconvert.errors import ToolError
from audioconvert.models import ToolCheck

pytestmark = pytest.mark.unit


def _by_name(checks: list[ToolCheck]) -> dict[str, ToolCheck]:
    return {check.name: check for check in checks}


def test_find_tools_parses_canned_versions(fake_tools) -> None:
    checks = _by_name(tools.find_tools())

    assert checks["ffmpeg"].found and checks["ffmpeg"].version == "7.1"
    assert checks["ffprobe"].found and checks["ffprobe"].version == "7.1"
    assert checks["lame"].found and checks["lame"].version == "4.0"
    assert checks["lame"].warn is False
    assert checks["mpg123"].version == "1.33.7"
    assert checks["mp3val"].version == "0.1.8"
    assert checks["mp3packer"].version == "1.1"


def test_missing_required_tools_are_reported_with_brew_hints(fake_tools) -> None:
    fake_tools.installed.clear()
    checks = _by_name(tools.find_tools())

    for name in ("ffmpeg", "ffprobe", "lame"):
        assert checks[name].required is True
        assert checks[name].found is False
    assert "brew install ffmpeg" in checks["ffmpeg"].notes
    assert "brew install ffmpeg" in checks["ffprobe"].notes
    assert "brew install lame" in checks["lame"].notes
    assert checks["mpg123"].required is False
    assert checks["mpg123"].found is False


def test_missing_required_lists_only_required_rows(fake_tools) -> None:
    fake_tools.installed = {"ffmpeg", "ffprobe"}
    missing = tools.missing_required(tools.find_tools())

    assert [check.name for check in missing] == ["lame"]


@pytest.mark.parametrize(
    ("version", "supported"),
    [
        ("4.0", True),
        ("4.0.1", True),
        ("3.100", False),
        ("3.100.1", False),
        ("3.101", False),
        ("3.99", False),
        ("4.00", False),
        ("4.01", False),
        ("4.1", False),
    ],
)
def test_is_supported_lame(version: str, supported: bool) -> None:
    assert tools.is_supported_lame(version) is supported


def test_lame_3101_warns_and_is_still_found(fake_tools) -> None:
    fake_tools.output["lame"] = "LAME 64bits version 3.101 (http://lame.sourceforge.net/)\n"
    lame = _by_name(tools.find_tools())["lame"]

    assert lame.found is True
    assert lame.version == "3.101"
    assert lame.warn is True
    assert "4.0.x" in lame.notes


def test_lame_3100_now_warns(fake_tools) -> None:
    # D-001: 4.0.x is the supported version; the previous release only warns.
    fake_tools.output["lame"] = "LAME 64bits version 3.100 (http://lame.sourceforge.net/)\n"
    lame = _by_name(tools.find_tools())["lame"]

    assert lame.found is True
    assert lame.version == "3.100"
    assert lame.warn is True
    assert "4.0.x" in lame.notes


def test_unreadable_lame_version_warns(fake_tools) -> None:
    fake_tools.output["lame"] = "something else entirely\n"
    lame = _by_name(tools.find_tools())["lame"]

    assert lame.found is True
    assert lame.version is None
    assert lame.warn is True


def test_lame_alternative_banner_order_is_parsed(fake_tools) -> None:
    fake_tools.output["lame"] = "LAME 3.100 64bits (http://lame.sourceforge.net/)\n"

    assert _by_name(tools.find_tools())["lame"].version == "3.100"


def test_ffmpeg_has_soxr_reads_buildconf(fake_tools) -> None:
    assert tools.ffmpeg_has_soxr("/fake/bin/ffmpeg") is True

    fake_tools.buildconf = "configuration: --enable-gpl --enable-libmp3lame\n"
    assert tools.ffmpeg_has_soxr("/fake/bin/ffmpeg") is False


def test_probe_timeout_is_reported_not_raised(fake_tools, monkeypatch: pytest.MonkeyPatch) -> None:
    def hung(args, *, timeout_s, input=None, check=True):  # a binary that never exits
        raise ToolError(args, None, f"timed out after {timeout_s:g} s")

    monkeypatch.setattr(proc, "run", hung)
    checks = _by_name(tools.find_tools())

    assert checks["ffmpeg"].found is True
    assert checks["ffmpeg"].version is None
    assert tools.ffmpeg_has_soxr("/fake/bin/ffmpeg") is False


def test_check_libsoxr_without_ffmpeg(fake_tools) -> None:
    fake_tools.installed.discard("ffmpeg")
    row = tools.check_libsoxr()

    assert row.found is False
    assert row.required is False


def test_check_python_modules_reports_missing_optional_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_import(name: str) -> object:
        if name == "onnxruntime":
            raise ModuleNotFoundError("No module named 'onnxruntime'", name="onnxruntime")
        return object()

    monkeypatch.setattr(tools.importlib, "import_module", fake_import)
    rows = _by_name(tools.check_python_modules())

    assert rows["onnxruntime"].found is False
    assert rows["onnxruntime"].required is False
    assert "uv sync --all-extras" in rows["onnxruntime"].notes
    assert rows["soxr"].found is True
    assert rows["soxr"].required is True


def test_check_python_modules_reports_broken_import_without_crashing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(name: str) -> object:
        if name == "mutagen":
            raise OSError("Library not loaded: libbroken.dylib")
        return object()

    monkeypatch.setattr(tools.importlib, "import_module", broken)
    mutagen = _by_name(tools.check_python_modules())["mutagen"]

    assert mutagen.found is False
    assert mutagen.required is True
    assert "import failed" in mutagen.notes
    assert "OSError" in mutagen.notes
