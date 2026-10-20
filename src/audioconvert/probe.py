"""ffprobe wrapper (spec §7.2). Read-only: describes a file, never touches it."""

import json
import math
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from audioconvert import proc
from audioconvert.errors import MissingToolError, ProbeError, ToolError
from audioconvert.models import ProbeInfo

PROBE_TIMEOUT_S = 30.0  # spec §13

LOSSLESS_CODECS = frozenset(
    {
        "flac",
        "alac",
        "ape",
        "wavpack",
        "tta",
        "mlp",
        "truehd",
        "dsd_lsbf",
        "dsd_msbf",
        "dsd_lsbf_planar",
        "dsd_msbf_planar",
    }
)

# Sample-entry tags of encrypted MP4 audio: FairPlay (`.m4p`) and common encryption. ffmpeg
# cannot decode either (spec §7.2). Not checked against real protected files: none on hand.
_ENCRYPTED_CODEC_TAGS = frozenset({"drms", "enca"})


def _as_float(value: Any) -> float | None:
    """ffprobe prints numbers as strings and uses "N/A" or omits the key when it has no value."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _as_int(value: Any) -> int | None:
    number = _as_float(value)
    return int(number) if number is not None else None


def _is_real_video(stream: Mapping[str, Any]) -> bool:
    # Cover art is a video stream flagged attached_pic; it must not make an M4A or MP3 "video".
    if stream.get("codec_type") != "video":
        return False
    disposition = stream.get("disposition") or {}
    return disposition.get("attached_pic") != 1


def _tags(*sources: Any) -> dict[str, str]:
    tags: dict[str, str] = {}
    for source in sources:
        if isinstance(source, Mapping):
            tags.update({str(key).lower(): str(value) for key, value in source.items()})
    return tags


def parse_ffprobe_json(data: Mapping[str, Any]) -> ProbeInfo:
    """Turn `ffprobe -print_format json -show_format -show_streams` output into a ProbeInfo.

    Raises `ProbeError` with the spec §7.2 reason: `no_audio_stream`, `no_duration`,
    `undecodable` (encrypted) or `probe_failed` (no usable sample rate or channel count).
    """
    streams = data.get("streams") or []
    fmt = data.get("format") or {}

    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if audio is None:
        raise ProbeError("no_audio_stream", "ffprobe found no audio stream")

    codec_name = str(audio.get("codec_name") or "unknown")
    if str(audio.get("codec_tag_string") or "").lower() in _ENCRYPTED_CODEC_TAGS:
        raise ProbeError("undecodable", f"encrypted audio ({audio['codec_tag_string']})")

    # ffprobe trusts the file extension: junk named x.flac still "has" a flac stream, with sample
    # rate 0, no channels and no duration. That is a failed probe, not a duration problem.
    sample_rate_hz = _as_int(audio.get("sample_rate"))
    channels = _as_int(audio.get("channels"))
    if not sample_rate_hz or sample_rate_hz <= 0 or not channels or channels <= 0:
        raise ProbeError("probe_failed", "audio stream has no sample rate or channel count")

    # Stream duration first, then format duration: the first one that is a number counts.
    duration_s = next(
        (
            d
            for d in (_as_float(audio.get("duration")), _as_float(fmt.get("duration")))
            if d is not None
        ),
        None,
    )
    if duration_s is None or duration_s <= 0:
        raise ProbeError("no_duration", "ffprobe reported no positive duration")

    bit_rate_bps = next(
        (b for b in (_as_int(audio.get("bit_rate")), _as_int(fmt.get("bit_rate"))) if b),
        None,
    )

    return ProbeInfo(
        container=str(fmt.get("format_name") or ""),
        codec_name=codec_name,
        duration_s=duration_s,
        sample_rate_hz=sample_rate_hz,
        channels=channels,
        bit_rate_bps=bit_rate_bps,
        has_video=any(_is_real_video(s) for s in streams),
        is_lossless=codec_name in LOSSLESS_CODECS or codec_name.startswith("pcm_"),
        tags=_tags(fmt.get("tags"), audio.get("tags")),
    )


def probe(src: Path) -> ProbeInfo:
    """Run ffprobe on `src` (30 s limit) and parse the result.

    A broken file raises `ProbeError`; a missing ffprobe raises `MissingToolError`.
    """
    if src.suffix.lower() == ".m4p":  # FairPlay-protected iTunes purchase
        raise ProbeError("undecodable", "DRM-protected .m4p file")
    if shutil.which("ffprobe") is None:
        raise MissingToolError("ffprobe not found; run: brew install ffmpeg")

    argv = [
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(src),
    ]
    try:
        result = proc.run(argv, timeout_s=PROBE_TIMEOUT_S)
    except ToolError as exc:
        raise ProbeError("probe_failed", str(exc)) from exc

    try:
        data = json.loads(result.stdout)
    except ValueError as exc:
        raise ProbeError("probe_failed", "ffprobe printed no valid JSON") from exc
    if not isinstance(data, dict):
        raise ProbeError("probe_failed", "ffprobe printed an unexpected JSON shape")
    return parse_ffprobe_json(data)
