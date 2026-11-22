"""Strict decoder checks and the full MP3 validator (spec §11)."""

import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np

from audioconvert import audio_io, proc
from audioconvert.models import ValidationReport
from audioconvert.validate.frames import scan


def ffprobe_info(path: Path) -> dict[str, Any]:
    result = proc.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        timeout_s=30.0,
    )
    return json.loads(result.stdout.decode("utf-8", errors="replace"))


def validate_mp3(
    path: Path,
    *,
    expected_channels: int,
    expected_samples: int,
    src_head_pcm: np.ndarray | None = None,
) -> ValidationReport:
    problems: list[str] = []
    try:
        info = ffprobe_info(path)
        fmt = info.get("format", {})
        streams = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
        if fmt.get("format_name") != "mp3" or len(info.get("streams", [])) != 1:
            problems.append("container")
        if not streams:
            problems.append("no_audio")
        else:
            stream = streams[0]
            if (
                stream.get("codec_name") != "mp3"
                or int(stream.get("sample_rate", 0)) != 44100
                or int(stream.get("channels", 0)) != expected_channels
            ):
                problems.append("stream_properties")
    except Exception as exc:
        problems.append(f"ffprobe:{type(exc).__name__}")

    frames = scan(path)
    problems += [f"frames:{p}" for p in frames.problems]
    if not frames.has_xing or not frames.has_lame:
        problems.append("xing_lame")

    try:
        proc.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-err_detect",
                "+crccheck+bitstream+buffer+explode",
                "-i",
                str(path),
                "-f",
                "null",
                "-",
            ],
            timeout_s=audio_io.full_timeout_s(0.0),
        )
    except Exception as exc:
        problems.append(f"ffmpeg_decode:{type(exc).__name__}")

    if shutil.which("mpg123"):
        try:
            proc.run(["mpg123", "-t", "-q", str(path)], timeout_s=audio_io.full_timeout_s(0.0))
        except Exception as exc:
            problems.append(f"mpg123:{type(exc).__name__}")

    decoded = audio_io.decode_pcm(
        path, channels_out=expected_channels, timeout_s=audio_io.full_timeout_s(0.0)
    )
    n = len(decoded)
    if n != expected_samples:
        problems.append(f"sample_count:{n}")
    if src_head_pcm is not None and n:
        a = decoded[: min(n, 1_323_000)].astype(np.float64).mean(axis=1)
        b = src_head_pcm[: min(len(src_head_pcm), len(a))].astype(np.float64)
        if a.ndim == 2:
            a = a.mean(axis=1)
        if b.ndim == 2:
            b = b.mean(axis=1)
        m = min(len(a), len(b))
        if m and np.linalg.norm(a[:m]) * np.linalg.norm(b[:m]) > 0:
            corr = float(
                np.dot(a[:m], b[:m]) / (np.linalg.norm(a[:m]) * np.linalg.norm(b[:m]) + 1e-12)
            )
            if corr < 0.9:
                problems.append("pcm_correlation")
    return ValidationReport(not problems, tuple(problems), frames.frames, float(n / 44100), n)
