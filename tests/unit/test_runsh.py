"""`run.sh` interactive media prompt (spec §4.2, §22.2)."""

import os
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]


def _stub_uv(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    uv = bin_dir / "uv"
    uv.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$ARGS_FILE"\n')
    uv.chmod(0o755)
    return bin_dir


def _run_interactive(answers: list[str], tmp_path: Path) -> list[str]:
    args_file = tmp_path / "args.txt"
    env = dict(
        os.environ, PATH=f"{_stub_uv(tmp_path)}:{os.environ['PATH']}", ARGS_FILE=str(args_file)
    )
    proc = subprocess.run(
        ["bash", str(ROOT / "run.sh"), "--cli"],
        input="\n".join(answers) + "\n",
        text=True,
        capture_output=True,
        timeout=30,
        env=env,
        cwd=tmp_path,
    )
    assert proc.returncode == 0, proc.stderr
    return args_file.read_text().splitlines()


def test_media_question_maps_to_audio_images_auto(tmp_path: Path) -> None:
    folder = tmp_path / "library"
    folder.mkdir()
    for answer, flag in (("a", "--media\naudio"), ("i", "--media\nimages"), ("b", "--media\nauto")):
        args = _run_interactive(["d", str(folder), answer, str(tmp_path / "out")], tmp_path)
        assert flag in "\n".join(args)


def test_media_question_reprompts_until_valid(tmp_path: Path) -> None:
    folder = tmp_path / "library"
    folder.mkdir()
    (folder / "x.jpg").write_bytes(b"x" * 10)
    args = _run_interactive(["f", str(folder / "x.jpg"), "?", "i", ""], tmp_path)
    assert "--media\nimages" in "\n".join(args)
