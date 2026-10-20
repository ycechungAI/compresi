"""Shared fixtures. Unit tests never run real external tools; they use FakeTools instead."""

import shutil
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from audioconvert import proc

# Canned version banners for parser tests. LAME 4.0, mpg123 1.33.7 and mp3val 0.1.8 are real
# banners (T0.2 follow-up, T0.7); the mp3packer banner is still a guess (spike T0.6).
CANNED_VERSION_OUTPUT: dict[str, str] = {
    "ffmpeg": (
        "ffmpeg version 7.1 Copyright (c) 2000-2024 the FFmpeg developers\nbuilt with clang\n"
    ),
    "ffprobe": "ffprobe version 7.1 Copyright (c) 2007-2024 the FFmpeg developers\n",
    "lame": "LAME 64bits version 4.0 (https://lame.sourceforge.io)\n",
    "mpg123": "mpg123 1.33.7\n",
    "mp3val": (
        "MP3val - a program for MPEG audio stream validation.\n"
        "Version 0.1.8.\n\n"
        "Usage: mp3val <files to validate> [options]\n"
    ),
    "mp3packer": "mp3packer v1.1\n",
}

CANNED_BUILDCONF = "configuration: --enable-gpl --enable-libmp3lame --enable-libsoxr\n"


@dataclass
class FakeTools:
    """Stands in for PATH lookup and subprocess probes, so doctor tests run on any machine."""

    installed: set[str] = field(default_factory=lambda: set(CANNED_VERSION_OUTPUT))
    output: dict[str, str] = field(default_factory=lambda: dict(CANNED_VERSION_OUTPUT))
    buildconf: str = CANNED_BUILDCONF

    def which(self, name: str) -> str | None:
        return f"/fake/bin/{name}" if name in self.installed else None

    def run(
        self,
        args: Sequence[str],
        *,
        input: bytes | None = None,
        timeout_s: float,
        check: bool = True,
    ) -> proc.ProcResult:
        name = Path(args[0]).name
        text = self.buildconf if "-buildconf" in args else self.output.get(name, "")
        return proc.ProcResult(tuple(args), 0, text.encode(), b"")


@pytest.fixture
def fake_tools(monkeypatch: pytest.MonkeyPatch) -> FakeTools:
    fake = FakeTools()
    monkeypatch.setattr(shutil, "which", fake.which)
    monkeypatch.setattr(proc, "run", fake.run)
    return fake
