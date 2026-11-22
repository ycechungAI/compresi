"""CLI surface: command list, stub exit codes, and `doctor` exit codes (spec §4.1, §17)."""

import pytest
from typer.testing import CliRunner

from audioconvert import tools
from audioconvert.cli import app
from audioconvert.models import ToolCheck

pytestmark = pytest.mark.unit

COMMANDS = ("convert", "classify", "doctor", "train-predictor", "bench")
STUBS = ("classify", "train-predictor", "bench")  # convert is wired for images (T11.3–T11.6)

runner = CliRunner()


def _python_rows_all_ok() -> list[ToolCheck]:
    """Stands in for the real imports so the CLI tests do not depend on what is installed."""
    return [ToolCheck(name, True, True, "1.0", "") for name in ("soxr", "mutagen", "PIL")]


@pytest.fixture
def python_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools, "check_python_modules", _python_rows_all_ok)


def test_help_lists_the_five_commands() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    for command in COMMANDS:
        assert command in result.output


@pytest.mark.parametrize("command", STUBS)
def test_stub_commands_say_not_implemented_and_exit_2(command: str) -> None:
    result = runner.invoke(app, [command, "some/path", "-r", "--dry-run"])

    assert result.exit_code == 2
    assert "not implemented" in result.output


def test_doctor_exits_0_when_everything_is_found(fake_tools, python_ok) -> None:
    result = runner.invoke(app, ["doctor"])

    assert result.exit_code == 0, result.output
    assert "ffmpeg" in result.output
    assert "4.0" in result.output
    assert "warning" not in result.output
    assert "Required dependencies missing" not in result.output


def test_doctor_exits_3_when_ffmpeg_is_missing(fake_tools, python_ok) -> None:
    fake_tools.installed.discard("ffmpeg")
    fake_tools.installed.discard("ffprobe")
    result = runner.invoke(app, ["doctor"])

    assert result.exit_code == 3
    assert "brew install ffmpeg" in result.output
    assert "Required dependencies missing" in result.output


def test_doctor_warns_on_lame_3101_and_still_exits_0(fake_tools, python_ok) -> None:
    fake_tools.output["lame"] = "LAME 64bits version 3.101 (http://lame.sourceforge.net/)\n"
    result = runner.invoke(app, ["doctor"])

    assert result.exit_code == 0, result.output
    assert "warning" in result.output
    assert "3.101" in result.output


def test_doctor_exits_3_when_a_required_python_module_is_missing(
    fake_tools, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = _python_rows_all_ok()
    rows[0] = ToolCheck("soxr", True, False, None, "not installed; run: uv sync --all-extras")
    monkeypatch.setattr(tools, "check_python_modules", lambda: rows)
    result = runner.invoke(app, ["doctor"])

    assert result.exit_code == 3
