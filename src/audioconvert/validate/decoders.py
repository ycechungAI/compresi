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
        all_streams = info.get("streams", [])
        non_art = [s for s in all_streams if not s.get("disposition", {}).get("attached_pic")]
        streams = [s for s in all_streams if s.get("codec_type") == "audio"]
        if fmt.get("format_name") != "mp3" or len(non_art) != 1:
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

    timeout = audio_io.full_timeout_s(expected_samples / 44_100)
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
            timeout_s=timeout,
        )
    except Exception as exc:
        problems.append(f"ffmpeg_decode:{type(exc).__name__}")

    if shutil.which("mpg123"):
        try:
            proc.run(["mpg123", "-t", "-q", str(path)], timeout_s=timeout)
        except Exception as exc:
            problems.append(f"mpg123:{type(exc).__name__}")

    n = 0
    head_want = len(src_head_pcm) if src_head_pcm is not None else 0
    head_chunks: list[np.ndarray] = []
    head_have = 0
    for block in audio_io.stream_pcm(path, channels_out=expected_channels, timeout_s=timeout):
        n += len(block)
        if head_want and head_have < head_want:
            take = min(len(block), head_want - head_have)
            head_chunks.append(block[:take])
            head_have += take
    if abs(n - expected_samples) > 2304:
        problems.append(f"sample_count:{n}")
    if src_head_pcm is not None and head_chunks:
        a = np.concatenate(head_chunks, axis=0).astype(np.float64)
        b = src_head_pcm.astype(np.float64)
        if a.ndim == 2:
            a = a.mean(axis=1)
        if b.ndim == 2:
            b = b.mean(axis=1)
        m = min(len(a), len(b))
        if m:
            ref_rms = float(np.sqrt(np.mean(b[:m] ** 2)))
            denom = float(np.linalg.norm(a[:m]) * np.linalg.norm(b[:m]))
            if ref_rms > 1e-3 and denom > 0:
                corr = float(np.dot(a[:m], b[:m]) / (denom + 1e-12))
                if corr < 0.9:
                    problems.append("pcm_correlation")
    return ValidationReport(not problems, tuple(problems), frames.frames, float(n / 44100), n)
