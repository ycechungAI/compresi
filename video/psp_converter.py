#!/usr/bin/env python3
"""
PSP Video Converter

Converts common video formats (MP4, MKV, AVI, MOV, M4V, WebM, FLV, WMV,
MPEG/MPG, TS/M2TS, 3GP, OGV, VOB) into Sony PSP-compatible MP4 files at
480x272 resolution (H.264/AVC Main or Baseline Profile Level 3.0 + AAC)
and appends '_psp' to the output filename.

Default workflow:
- Recursively scans the 'convert/' folder (including subfolders), smallest files first.
- Auto-allocates 2, 4, or 8 CPUs based on the host computer (overridable via --cpus).
- Processes a queue of up to 3 videos concurrently with live progress % and ETA.
- Automatically detects and burns (hardcodes) English subtitles (embedded ASS/SRT/PGS
  or external .srt/.ass) into the video frames so they display on Sony PSP hardware.
- Automatically splits videos longer than 120 minutes into even parts
  ('_Part1_psp.mp4', '_Part2_psp.mp4', ...) so the MP4 moov index stays within
  the Sony PSP's RAM limit and avoids 'Unsupported Data' errors.
- Moves each finished '*_psp.mp4' file into 'done/' (mirroring subfolders) and
  deletes the original source file only after all parts succeed and move.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

SUPPORTED_EXTENSIONS = {
    ".mp4",
    ".mkv",
    ".avi",
    ".mov",
    ".m4v",
    ".webm",
    ".flv",
    ".wmv",
    ".mpeg",
    ".mpg",
    ".ts",
    ".m2ts",
    ".3gp",
    ".ogv",
    ".vob",
}
TEXT_SUBTITLE_CODECS = {"ass", "ssa", "subrip", "srt", "mov_text", "webvtt", "text"}
IMAGE_SUBTITLE_CODECS = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle"}
ENGLISH_LANG_CODES = {"eng", "en", "en-us", "en-gb", "english"}

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_INPUT_DIR = BASE_DIR / "convert"
DEFAULT_OUTPUT_DIR = BASE_DIR / "done"
DEFAULT_WORKERS = 3
DEFAULT_MAX_PART_MINUTES = 120.0
CPU_ALLOCATION_CHOICES = (2, 4, 8)
PSP_WIDTH = 480
PSP_HEIGHT = 272
DEFAULT_RESOLUTION = "psp"
RESOLUTION_PRESETS: dict[str, Tuple[int, int, str]] = {
    "psp": (480, 272, "PSP (480x272)"),
    "480pw": (854, 480, "480pw - Widescreen 16:9 (854x480)"),
    "480p": (640, 480, "480p - 4:3 (640x480)"),
    "480pd": (720, 480, "480pd - NTSC DVD (720x480)"),
    "720p": (960, 720, "720p - 4:3 (960x720)"),
    "720pw": (1280, 720, "720pw - Widescreen 16:9 (1280x720)"),
}
RESOLUTION_CHOICES = tuple(RESOLUTION_PRESETS.keys())
ASPECT_RATIO_CHOICES = ("16:9", "4:3", "ntsc-dvd")
PROGRESS_INTERVAL_SECONDS = 5.0
FALLBACK_BIN_DIRS = (
    str(Path.home() / "homebrew" / "opt" / "ffmpeg-full" / "bin"),
    "/opt/homebrew/opt/ffmpeg-full/bin",
    "/usr/local/opt/ffmpeg-full/bin",
    str(Path.home() / "homebrew" / "bin"),
    "/opt/homebrew/bin",
    "/usr/local/bin",
)

_PRINT_LOCK = threading.Lock()
_LOG_CALLBACK: Optional[Callable[[str, bool], None]] = None
_SUBTITLES_FILTER_CACHE: dict[str, bool] = {}


class ConversionCancelled(Exception):
    """Raised when a conversion is cancelled by the user."""


def set_log_callback(callback: Optional[Callable[[str, bool], None]]) -> None:
    """Register an optional callback(message, is_error) for GUI log streaming."""
    global _LOG_CALLBACK
    with _PRINT_LOCK:
        _LOG_CALLBACK = callback


def _subprocess_kwargs() -> dict:
    """Hide flashing console windows on Windows when spawning FFmpeg from a GUI."""
    if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def log(message: str, *, error: bool = False) -> None:
    """Thread-safe logging to console or registered GUI callback."""
    with _PRINT_LOCK:
        cb = _LOG_CALLBACK
        if cb is not None:
            cb(message, error)
            return
        stream = sys.stderr if error else sys.stdout
        print(message, file=stream, flush=True)


def format_duration(seconds: Optional[float]) -> str:
    """Format seconds into a compact human-readable duration like 1h 04m 12s or 2m 15s."""
    if seconds is None or seconds < 0:
        return "unknown"
    total = int(round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    if minutes > 0:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def find_binary(name: str) -> str:
    """Locate an executable, preferring ffmpeg-full (which includes libass) when present."""
    for directory in FALLBACK_BIN_DIRS[:3]:
        candidate = Path(directory) / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)

    found = shutil.which(name)
    if found:
        return found

    for directory in FALLBACK_BIN_DIRS[3:]:
        candidate = Path(directory) / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)

    raise FileNotFoundError(
        f"'{name}' was not found on PATH or in {', '.join(FALLBACK_BIN_DIRS)}. "
        "Install FFmpeg first (for example: brew install ffmpeg-full)."
    )


def supports_subtitles_filter(ffmpeg_bin: str) -> bool:
    """Return True if the given FFmpeg binary supports the libass 'subtitles' filter."""
    if ffmpeg_bin in _SUBTITLES_FILTER_CACHE:
        return _SUBTITLES_FILTER_CACHE[ffmpeg_bin]

    result = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-filters"],
        capture_output=True,
        text=True,
        check=False,
        **_subprocess_kwargs(),
    )
    supported = any(
        " subtitles " in line for line in result.stdout.splitlines()
    )
    _SUBTITLES_FILTER_CACHE[ffmpeg_bin] = supported
    return supported


def detect_default_cpus() -> int:
    """Choose the highest supported CPU allocation (2, 4, or 8) that fits this machine."""
    host_cpus = os.cpu_count() or 2
    if host_cpus >= 8:
        return 8
    if host_cpus >= 4:
        return 4
    return 2


def compute_resource_plan(
    requested_cpus: int, requested_workers: int, total_files: int
) -> Tuple[int, int, int]:
    """
    Compute (effective_cpus, effective_workers, threads_per_worker) so concurrent
    FFmpeg jobs stay within the requested CPU budget (2, 4, or 8).
    """
    host_cpus = os.cpu_count() or 2
    effective_cpus = min(requested_cpus, host_cpus)
    effective_workers = max(1, min(requested_workers, total_files, effective_cpus))
    threads_per_worker = max(1, effective_cpus // effective_workers)
    return effective_cpus, effective_workers, threads_per_worker


def probe_streams(input_path: Path, ffprobe_bin: str) -> dict:
    """Inspect media streams and container metadata using ffprobe."""
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(input_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False, **_subprocess_kwargs())
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed for '{input_path.name}': {result.stderr.strip()}")
    return json.loads(result.stdout)


def has_audio_stream(probe_data: dict) -> bool:
    """Return True if the media file contains at least one audio stream."""
    return any(stream.get("codec_type") == "audio" for stream in probe_data.get("streams", []))


def find_external_subtitle(input_path: Path) -> Optional[Path]:
    """Check for a matching external English .ass/.ssa/.srt subtitle file beside input_path."""
    parent = input_path.parent
    stem = input_path.stem
    candidates = [
        parent / f"{stem}.en.ass",
        parent / f"{stem}.eng.ass",
        parent / f"{stem}.ass",
        parent / f"{stem}.en.srt",
        parent / f"{stem}.eng.srt",
        parent / f"{stem}.srt",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def select_english_subtitle_stream(probe_data: dict) -> Optional[Tuple[int, str, str]]:
    """
    Choose the best embedded English subtitle stream from ffprobe data.
    Returns (subtitle_stream_ordinal, codec_name, description) or None.
    """
    sub_streams = [
        s for s in probe_data.get("streams", []) if s.get("codec_type") == "subtitle"
    ]
    if not sub_streams:
        return None

    scored_en: List[Tuple[int, int, str, str]] = []
    scored_und: List[Tuple[int, int, str, str]] = []
    for sub_idx, stream in enumerate(sub_streams):
        codec = (stream.get("codec_name") or "").lower()
        if codec not in TEXT_SUBTITLE_CODECS and codec not in IMAGE_SUBTITLE_CODECS:
            continue

        tags = {k.lower(): str(v) for k, v in (stream.get("tags") or {}).items()}
        lang = tags.get("language", "").strip().lower()
        title = tags.get("title", "").strip()
        title_lower = title.lower()
        disposition = stream.get("disposition") or {}

        is_english = (
            lang in ENGLISH_LANG_CODES or lang.startswith("en-") or "english" in title_lower
        )
        if is_english:
            score = 100
            # Prefer full dialogue tracks over signs/songs/forced-only tracks.
            if "sign" in title_lower or "song" in title_lower or disposition.get("forced"):
                score -= 40
            if "sdh" in title_lower or "cc" in title_lower:
                score -= 5
            if codec in ("ass", "ssa"):
                score += 15
            elif codec in TEXT_SUBTITLE_CODECS:
                score += 10
            if disposition.get("default"):
                score += 5
            desc = f"{lang or 'eng'}/{codec}" + (f" ({title})" if title else "")
            scored_en.append((score, sub_idx, codec, desc))
        elif lang in ("", "und", "unk"):
            score = 50
            if disposition.get("default"):
                score += 20
            if "sign" in title_lower or "song" in title_lower:
                score -= 25
            if codec in ("ass", "ssa"):
                score += 15
            elif codec in TEXT_SUBTITLE_CODECS:
                score += 10
            desc = f"{lang or 'und'}/{codec}" + (f" ({title})" if title else "")
            scored_und.append((score, sub_idx, codec, desc))

    scored = scored_en or scored_und
    if not scored:
        return None

    scored.sort(key=lambda item: (-item[0], item[1]))
    _, best_idx, best_codec, best_desc = scored[0]
    return best_idx, best_codec, best_desc


def extract_subtitle_for_segment(
    input_path: Path,
    ffmpeg_bin: str,
    *,
    sub_ordinal: Optional[int],
    sub_codec: str,
    external_sub: Optional[Path],
    work_dir: Path,
    start_sec: Optional[float] = None,
    segment_duration: Optional[float] = None,
) -> Path:
    """
    Extract (and time-shift if splitting) the selected text subtitle track into
    a clean temporary .ass or .srt file inside work_dir so FFmpeg's subtitles
    filter stays in sync and avoids special-character path issues.
    """
    is_ass = (
        (external_sub is not None and external_sub.suffix.lower() in (".ass", ".ssa"))
        or sub_codec in ("ass", "ssa")
    )
    out_ext = ".ass" if is_ass else ".srt"
    out_sub = work_dir / f"sub{out_ext}"

    cmd: List[str] = [ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y"]
    if start_sec is not None and start_sec > 0:
        cmd.extend(["-ss", f"{start_sec:.3f}"])

    if external_sub is not None:
        cmd.extend(["-i", str(external_sub)])
    else:
        cmd.extend(["-i", str(input_path)])

    if segment_duration is not None:
        cmd.extend(["-t", f"{segment_duration:.3f}"])

    if external_sub is None and sub_ordinal is not None:
        cmd.extend(["-map", f"0:s:{sub_ordinal}"])

    if is_ass:
        cmd.extend(["-c:s", "ass"])
    else:
        cmd.extend(["-c:s", "srt"])

    cmd.append(str(out_sub))
    result = subprocess.run(cmd, capture_output=True, text=True, check=False, **_subprocess_kwargs())
    if result.returncode != 0 or not out_sub.is_file() or out_sub.stat().st_size == 0:
        raise RuntimeError(
            f"Failed to extract English subtitles for '{input_path.name}': {result.stderr.strip()}"
        )
    return out_sub


def escape_filter_path(path: Path) -> str:
    """Escape a filesystem path for use inside an FFmpeg filter argument."""
    text = str(path)
    text = text.replace("\\", "\\\\")
    text = text.replace(":", "\\:")
    text = text.replace("'", "\\'")
    text = text.replace("[", "\\[")
    text = text.replace("]", "\\]")
    return text


def get_media_duration(probe_data: dict) -> Optional[float]:
    """Extract duration in seconds from ffprobe metadata, if available."""
    fmt_dur = probe_data.get("format", {}).get("duration")
    if fmt_dur is not None:
        try:
            val = float(fmt_dur)
            if val > 0:
                return val
        except (TypeError, ValueError):
            pass

    for stream in probe_data.get("streams", []):
        if stream.get("codec_type") == "video" and stream.get("duration") is not None:
            try:
                val = float(stream["duration"])
                if val > 0:
                    return val
            except (TypeError, ValueError):
                pass
    return None


def compute_part_segments(
    duration: Optional[float], max_part_minutes: float
) -> List[Tuple[Optional[float], Optional[float]]]:
    """
    Split videos longer than max_part_minutes into equal-length (start_sec, dur_sec)
    segments so each output file's MP4 moov header stays within the PSP's RAM limit.
    Returns [(None, None)] when no splitting is needed.
    """
    max_part_seconds = max_part_minutes * 60.0
    if not duration or max_part_seconds <= 0 or duration <= max_part_seconds:
        return [(None, None)]

    num_parts = math.ceil(duration / max_part_seconds)
    part_length = duration / num_parts
    segments: List[Tuple[Optional[float], Optional[float]]] = []
    for idx in range(num_parts):
        start_sec = idx * part_length
        seg_dur = None if idx == num_parts - 1 else part_length
        segments.append((start_sec, seg_dur))
    return segments


def resolve_resolution(resolution: str, aspect_ratio: Optional[str] = None) -> str:
    """Resolve (resolution, optional aspect_ratio) into a canonical preset key."""
    res = resolution.strip().lower()
    if res not in RESOLUTION_PRESETS:
        raise ValueError(
            f"Unsupported resolution '{resolution}'. "
            f"Supported options: {', '.join(RESOLUTION_CHOICES)}"
        )
    if aspect_ratio is None:
        return res

    ar = aspect_ratio.strip().lower()
    if ar not in ASPECT_RATIO_CHOICES:
        raise ValueError(
            f"Unsupported aspect ratio '{aspect_ratio}'. "
            f"Supported options: {', '.join(ASPECT_RATIO_CHOICES)}"
        )
    if res == "psp":
        raise ValueError("Aspect ratio cannot be overridden for 'psp' (fixed 480x272).")
    if res in ("480p", "480pw", "480pd"):
        return {"16:9": "480pw", "4:3": "480p", "ntsc-dvd": "480pd"}[ar]
    if res in ("720p", "720pw"):
        if ar == "ntsc-dvd":
            raise ValueError("NTSC DVD aspect ratio is only supported for 480p resolution.")
        return {"16:9": "720pw", "4:3": "720p"}[ar]
    return res


def get_resolution_dimensions(resolution: str) -> Tuple[int, int]:
    """Return (width, height) for a named resolution preset."""
    key = resolution.strip().lower()
    if key not in RESOLUTION_PRESETS:
        raise ValueError(
            f"Unsupported resolution '{resolution}'. "
            f"Supported options: {', '.join(RESOLUTION_CHOICES)}"
        )
    width, height, _ = RESOLUTION_PRESETS[key]
    return width, height


def _has_resolution_suffix(stem: str) -> bool:
    return any(stem.endswith(f"_{res}") for res in RESOLUTION_PRESETS)


def _strip_resolution_suffix(stem: str) -> str:
    for res in sorted(RESOLUTION_PRESETS, key=len, reverse=True):
        suffix = f"_{res}"
        if stem.endswith(suffix):
            return stem[: -len(suffix)]
    return stem


def build_scale_filter(
    scale_mode: str, width: int = PSP_WIDTH, height: int = PSP_HEIGHT
) -> str:
    """Return the scaling/padding/framerate portion of the FFmpeg video filter graph."""
    if scale_mode == "pad":
        return (
            "fps=30000/1001,"
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,"
            "setsar=1"
        )
    if scale_mode == "crop":
        return (
            "fps=30000/1001,"
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},"
            "setsar=1"
        )
    if scale_mode == "stretch":
        return f"fps=30000/1001,scale={width}:{height},setsar=1"
    raise ValueError(f"Unsupported scale mode: {scale_mode}")


def build_video_filter(
    scale_mode: str,
    *,
    width: int = PSP_WIDTH,
    height: int = PSP_HEIGHT,
    subtitle_file: Optional[Path] = None,
    subtitle_is_ass: bool = False,
) -> str:
    """Return the full FFmpeg video filter graph, including subtitle burn-in if present."""
    scale_part = build_scale_filter(scale_mode, width=width, height=height)
    if subtitle_file is None:
        return scale_part

    escaped_sub = escape_filter_path(subtitle_file)
    if subtitle_is_ass:
        # Render ASS before scaling so original PlayResX/PlayResY layout is preserved.
        return f"subtitles='{escaped_sub}',{scale_part}"

    # Render SRT after scaling with crisp, readable styling.
    style = (
        "FontName=Arial,FontSize=18,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00000000,BorderStyle=1,Outline=1.2,Shadow=0.4,MarginV=12"
    )
    return f"{scale_part},subtitles='{escaped_sub}':force_style='{style}'"


def build_output_path(
    input_path: Path,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    relative_subdir: Optional[Path] = None,
    part_index: Optional[int] = None,
    resolution: str = DEFAULT_RESOLUTION,
) -> Path:
    """Generate the output path by appending optional '_PartN' and '_{resolution}.mp4'."""
    base_stem = _strip_resolution_suffix(input_path.stem)
    res_key = resolution.strip().lower()

    if part_index is not None:
        stem = f"{base_stem}_Part{part_index}_{res_key}"
    else:
        stem = f"{base_stem}_{res_key}"

    target_dir = output_dir / relative_subdir if relative_subdir else output_dir
    return target_dir / f"{stem}.mp4"


def build_temp_path(
    input_path: Path,
    working_dir: Path,
    part_index: Optional[int] = None,
    resolution: str = DEFAULT_RESOLUTION,
) -> Path:
    """Generate a temporary working path before moving to done/."""
    base_stem = _strip_resolution_suffix(input_path.stem)
    res_key = resolution.strip().lower()
    part_suffix = f"_Part{part_index}" if part_index is not None else ""
    return working_dir / f".tmp_{os.getpid()}_{threading.get_ident()}_{base_stem}{part_suffix}_{res_key}.mp4"


def build_ffmpeg_command(
    input_path: Path,
    target_path: Path,
    ffmpeg_bin: str,
    *,
    has_audio: bool,
    start_sec: Optional[float] = None,
    segment_duration: Optional[float] = None,
    subtitle_file: Optional[Path] = None,
    subtitle_is_ass: bool = False,
    image_sub_ordinal: Optional[int] = None,
    resolution: str = DEFAULT_RESOLUTION,
    scale_mode: str = "pad",
    profile: str = "main",
    crf: int = 24,
    video_bitrate: Optional[str] = None,
    maxrate: str = "1500k",
    bufsize: str = "3000k",
    audio_bitrate: str = "128k",
    preset: str = "slow",
    threads: int = 2,
) -> List[str]:
    """Construct the FFmpeg command for PSP-format MP4 conversion at the target resolution."""
    width, height = get_resolution_dimensions(resolution)
    cmd: List[str] = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostats",
        "-progress",
        "pipe:1",
        "-y",
    ]

    if start_sec is not None and start_sec > 0:
        cmd.extend(["-ss", f"{start_sec:.3f}"])

    cmd.extend(["-i", str(input_path)])

    if segment_duration is not None:
        cmd.extend(["-t", f"{segment_duration:.3f}"])

    # Sony PSP rejects AVC MP4 files without an audio stream ("Unsupported Data").
    if not has_audio:
        cmd.extend(
            [
                "-f",
                "lavfi",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000",
            ]
        )

    if image_sub_ordinal is not None:
        scale_part = build_scale_filter(scale_mode, width=width, height=height)
        filter_complex = (
            f"[0:v:0][0:s:{image_sub_ordinal}]overlay=eof_action=pass,{scale_part}[vout]"
        )
        cmd.extend(["-filter_complex", filter_complex, "-map", "[vout]"])
    else:
        vf = build_video_filter(
            scale_mode,
            width=width,
            height=height,
            subtitle_file=subtitle_file,
            subtitle_is_ass=subtitle_is_ass,
        )
        cmd.extend(["-map", "0:v:0", "-vf", vf])

    if has_audio:
        cmd.extend(["-map", "0:a:0"])
    else:
        cmd.extend(["-map", "1:a:0", "-shortest"])

    cmd.extend(
        [
            "-threads",
            str(threads),
            "-c:v",
            "libx264",
            "-profile:v",
            profile,
            "-level:v",
            "3.0",
            "-pix_fmt",
            "yuv420p",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-color_range",
            "tv",
            "-video_track_timescale",
            "30000",
            "-preset",
            preset,
            "-x264-params",
            f"ref=3:bframes=1:b-pyramid=none:weightp=0:threads={threads}",
        ]
    )

    if video_bitrate:
        cmd.extend(["-b:v", video_bitrate, "-maxrate", maxrate, "-bufsize", bufsize])
    else:
        cmd.extend(["-crf", str(crf), "-maxrate", maxrate, "-bufsize", bufsize])

    cmd.extend(
        [
            "-c:a",
            "aac",
            "-profile:a",
            "aac_low",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-b:a",
            audio_bitrate,
            "-movflags",
            "+faststart",
            "-f",
            "mp4",
            str(target_path),
        ]
    )
    return cmd


def collect_input_files(
    paths: Iterable[Path], recursive: bool = True, include_psp: bool = False
) -> List[Tuple[Path, Optional[Path]]]:
    """
    Expand file and directory arguments into a size-sorted (smallest first) list
    of (resolved_file_path, relative_subdir_or_None) pairs.
    """
    collected: List[Tuple[Path, Optional[Path]]] = []
    seen: set[Path] = set()

    for raw_path in paths:
        path = raw_path.expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"Input path does not exist: {raw_path}")

        if path.is_file():
            if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                raise ValueError(
                    f"Unsupported file format '{path.suffix}' for '{path.name}'. "
                    f"Supported formats: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
                )
            if path not in seen:
                seen.add(path)
                rel_subdir: Optional[Path] = None
                try:
                    rel_parent = path.parent.relative_to(DEFAULT_INPUT_DIR.resolve())
                    if str(rel_parent) != ".":
                        rel_subdir = rel_parent
                except ValueError:
                    pass
                collected.append((path, rel_subdir))
        elif path.is_dir():
            iterator = path.rglob("*") if recursive else path.iterdir()
            for candidate in sorted(iterator):
                if (
                    candidate.is_file()
                    and not candidate.name.startswith(".")
                    and candidate.suffix.lower() in SUPPORTED_EXTENSIONS
                    and (include_psp or not _has_resolution_suffix(candidate.stem))
                ):
                    resolved = candidate.resolve()
                    if resolved not in seen:
                        seen.add(resolved)
                        rel_parent = resolved.parent.relative_to(path)
                        rel_subdir = None if str(rel_parent) == "." else rel_parent
                        collected.append((resolved, rel_subdir))

    collected.sort(key=lambda item: (item[0].stat().st_size, str(item[0])))
    return collected


def _run_ffmpeg_with_progress(
    cmd: List[str],
    *,
    duration: Optional[float],
    label: str,
    progress_interval: float = PROGRESS_INTERVAL_SECONDS,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[int, str]:
    """Run FFmpeg and emit periodic percentage + ETA updates parsed from -progress pipe:1."""
    start_time = time.monotonic()
    last_log_time = start_time
    out_time_sec = 0.0
    speed_str = ""

    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
        **_subprocess_kwargs(),
    )

    stderr_lines: List[str] = []

    def _drain_stderr() -> None:
        assert process.stderr is not None
        for line in process.stderr:
            stderr_lines.append(line)

    stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
    stderr_thread.start()

    def _watch_cancel() -> None:
        if cancel_event is None:
            return
        while process.poll() is None:
            if cancel_event.wait(0.2):
                try:
                    process.terminate()
                except OSError:
                    pass
                return

    cancel_thread: Optional[threading.Thread] = None
    if cancel_event is not None:
        cancel_thread = threading.Thread(target=_watch_cancel, daemon=True)
        cancel_thread.start()

    assert process.stdout is not None
    for raw_line in process.stdout:
        if cancel_event is not None and cancel_event.is_set():
            break
        line = raw_line.strip()
        if not line or "=" not in line:
            continue
        key, value = line.split("=", 1)

        if key == "out_time_us":
            try:
                out_time_sec = max(0.0, int(value) / 1_000_000.0)
            except ValueError:
                pass
        elif key == "out_time_ms" and out_time_sec == 0.0:
            try:
                out_time_sec = max(0.0, int(value) / 1_000_000.0)
            except ValueError:
                pass
        elif key == "speed":
            speed_str = value.strip()
        elif key == "progress":
            now = time.monotonic()
            if value == "continue" and (now - last_log_time) >= progress_interval:
                elapsed = now - start_time
                if duration and duration > 0 and out_time_sec > 0:
                    pct = min(99.9, (out_time_sec / duration) * 100.0)
                    eta = (elapsed / (out_time_sec / duration)) - elapsed
                    speed_note = f" @ {speed_str}" if speed_str and speed_str != "N/A" else ""
                    log(
                        f"{label} {pct:5.1f}%{speed_note} | "
                        f"elapsed {format_duration(elapsed)} | ETA {format_duration(eta)}"
                    )
                else:
                    speed_note = f" @ {speed_str}" if speed_str and speed_str != "N/A" else ""
                    log(
                        f"{label} encoded {format_duration(out_time_sec)}{speed_note} | "
                        f"elapsed {format_duration(elapsed)}"
                    )
                last_log_time = now

    if cancel_event is not None and cancel_event.is_set():
        try:
            process.terminate()
            process.wait(timeout=3.0)
        except Exception:
            try:
                process.kill()
            except OSError:
                pass
        stderr_thread.join(timeout=2.0)
        raise ConversionCancelled(f"Cancelled '{label}'")

    return_code = process.wait()
    stderr_thread.join(timeout=5.0)
    if cancel_thread is not None:
        cancel_thread.join(timeout=0.5)
    return return_code, "".join(stderr_lines).strip()


def convert_video(
    input_path: Path,
    *,
    output_dir: Optional[Path] = DEFAULT_OUTPUT_DIR,
    relative_subdir: Optional[Path] = None,
    resolution: str = DEFAULT_RESOLUTION,
    scale_mode: str = "pad",
    profile: str = "main",
    crf: int = 24,
    video_bitrate: Optional[str] = None,
    maxrate: str = "1500k",
    bufsize: str = "3000k",
    audio_bitrate: str = "128k",
    preset: str = "slow",
    threads: int = 2,
    max_part_minutes: float = DEFAULT_MAX_PART_MINUTES,
    burn_subtitles: bool = True,
    overwrite: bool = False,
    delete_original: bool = True,
    progress_label: Optional[str] = None,
    progress_interval: float = PROGRESS_INTERVAL_SECONDS,
    ffmpeg_bin: Optional[str] = None,
    ffprobe_bin: Optional[str] = None,
    cancel_event: Optional[threading.Event] = None,
) -> List[Path]:
    """
    Convert a single video to one or more PSP-format MP4 files at the chosen
    resolution (auto-splitting videos longer than max_part_minutes and burning
    English subtitles when present), move finished files into output_dir
    (default: done/), and delete the original file upon success.
    """
    get_resolution_dimensions(resolution)
    input_path = input_path.expanduser().resolve()
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    if input_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported format '{input_path.suffix}'. "
            f"Expected one of: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )

    ffmpeg_path = ffmpeg_bin or find_binary("ffmpeg")
    ffprobe_path = ffprobe_bin or find_binary("ffprobe")

    resolved_output_dir = (
        output_dir.expanduser().resolve() if output_dir is not None else DEFAULT_OUTPUT_DIR
    )

    probe_data = probe_streams(input_path, ffprobe_path)
    audio_present = has_audio_stream(probe_data)
    duration = get_media_duration(probe_data)

    # Detect English subtitles (external .ass/.srt or embedded track)
    external_sub: Optional[Path] = None
    embedded_sub: Optional[Tuple[int, str, str]] = None
    if burn_subtitles:
        external_sub = find_external_subtitle(input_path)
        if external_sub is None:
            embedded_sub = select_english_subtitle_stream(probe_data)

    needs_text_sub = external_sub is not None or (
        embedded_sub is not None and embedded_sub[1] in TEXT_SUBTITLE_CODECS
    )
    if needs_text_sub and not supports_subtitles_filter(ffmpeg_path):
        raise RuntimeError(
            f"English text subtitles detected in '{input_path.name}', but '{ffmpeg_path}' "
            "does not include the libass 'subtitles' filter. Install ffmpeg-full "
            "(brew install ffmpeg-full) so subtitles can be burned into PSP videos."
        )

    segments = compute_part_segments(duration, max_part_minutes)
    is_split = len(segments) > 1

    planned_outputs: List[Tuple[Path, Optional[float], Optional[float], Optional[int]]] = []
    for idx, (start_sec, seg_dur) in enumerate(segments, start=1):
        part_num = idx if is_split else None
        out_path = build_output_path(
            input_path,
            output_dir=resolved_output_dir,
            relative_subdir=relative_subdir,
            part_index=part_num,
            resolution=resolution,
        )
        if out_path.exists() and not overwrite:
            raise FileExistsError(
                f"Output file already exists: '{out_path}'. Use --overwrite to replace it."
            )
        planned_outputs.append((out_path, start_sec, seg_dur, part_num))

    base_label = progress_label or f"[{input_path.name}]"
    if external_sub is not None:
        log(f"{base_label} | Burning external English subtitles: {external_sub.name}")
    elif embedded_sub is not None:
        log(f"{base_label} | Burning embedded English subtitles: {embedded_sub[2]}")

    if is_split:
        log(
            f"{base_label} | Duration {format_duration(duration)} exceeds "
            f"{int(max_part_minutes)}m PSP limit -> splitting into {len(planned_outputs)} parts"
        )

    produced_outputs: List[Path] = []
    for out_path, start_sec, seg_dur, part_num in planned_outputs:
        if cancel_event is not None and cancel_event.is_set():
            raise ConversionCancelled(f"Cancelled '{input_path.name}'")
        temp_path = build_temp_path(
            input_path, input_path.parent, part_index=part_num, resolution=resolution
        )
        part_label = (
            f"{base_label} [Part {part_num}/{len(planned_outputs)}]"
            if part_num is not None
            else base_label
        )
        expected_dur = (
            seg_dur
            if seg_dur is not None
            else (
                duration - start_sec
                if duration is not None and start_sec is not None
                else duration
            )
        )

        with tempfile.TemporaryDirectory(prefix="psp_sub_") as sub_tmp:
            subtitle_file: Optional[Path] = None
            subtitle_is_ass = False
            image_sub_ordinal: Optional[int] = None

            if external_sub is not None:
                subtitle_is_ass = external_sub.suffix.lower() in (".ass", ".ssa")
                subtitle_file = extract_subtitle_for_segment(
                    input_path,
                    ffmpeg_path,
                    sub_ordinal=None,
                    sub_codec="ass" if subtitle_is_ass else "srt",
                    external_sub=external_sub,
                    work_dir=Path(sub_tmp),
                    start_sec=start_sec,
                    segment_duration=seg_dur,
                )
            elif embedded_sub is not None:
                sub_ord, sub_codec, _ = embedded_sub
                if sub_codec in IMAGE_SUBTITLE_CODECS:
                    image_sub_ordinal = sub_ord
                else:
                    subtitle_is_ass = sub_codec in ("ass", "ssa")
                    subtitle_file = extract_subtitle_for_segment(
                        input_path,
                        ffmpeg_path,
                        sub_ordinal=sub_ord,
                        sub_codec=sub_codec,
                        external_sub=None,
                        work_dir=Path(sub_tmp),
                        start_sec=start_sec,
                        segment_duration=seg_dur,
                    )

            cmd = build_ffmpeg_command(
                input_path,
                temp_path,
                ffmpeg_path,
                has_audio=audio_present,
                start_sec=start_sec,
                segment_duration=seg_dur,
                subtitle_file=subtitle_file,
                subtitle_is_ass=subtitle_is_ass,
                image_sub_ordinal=image_sub_ordinal,
                resolution=resolution,
                scale_mode=scale_mode,
                profile=profile,
                crf=crf,
                video_bitrate=video_bitrate,
                maxrate=maxrate,
                bufsize=bufsize,
                audio_bitrate=audio_bitrate,
                preset=preset,
                threads=threads,
            )

            try:
                return_code, err_detail = _run_ffmpeg_with_progress(
                    cmd,
                    duration=expected_dur,
                    label=part_label,
                    progress_interval=progress_interval,
                    cancel_event=cancel_event,
                )
                if return_code != 0:
                    suffix = f": {err_detail}" if err_detail else ""
                    raise RuntimeError(
                        f"FFmpeg conversion failed for '{input_path.name}' "
                        f"(exit code {return_code}){suffix}"
                    )

                if not temp_path.is_file() or temp_path.stat().st_size == 0:
                    raise RuntimeError(f"Converted output was empty for '{input_path.name}'.")

                out_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(temp_path), str(out_path))
                produced_outputs.append(out_path)
            except Exception:
                if temp_path.exists():
                    temp_path.unlink(missing_ok=True)
                raise

    if delete_original and all(input_path.resolve() != p.resolve() for p in produced_outputs):
        input_path.unlink()

    return produced_outputs


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Convert videos (.mp4, .mkv, .avi, .mov, .m4v, .webm, .flv, .wmv, "
            ".mpeg/.mpg, .ts/.m2ts, .3gp, .ogv, .vob) to Sony PSP-compatible MP4 "
            "format (480x272 H.264/AVC + AAC) and append '_psp' to the filename. "
            "Automatically burns in English subtitles when present and splits videos "
            "longer than 120 minutes into even parts."
        )
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        type=Path,
        default=None,
        help=(
            "Optional input video file(s) or directory(ies). "
            f"Defaults to '{DEFAULT_INPUT_DIR}'."
        ),
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Directory for finished files (default: '{DEFAULT_OUTPUT_DIR}').",
    )
    parser.add_argument(
        "--cpus",
        type=int,
        choices=CPU_ALLOCATION_CHOICES,
        default=None,
        help=(
            "Total CPUs to allocate (2, 4, or 8). "
            "Defaults automatically based on this computer's CPU count."
        ),
    )
    parser.add_argument(
        "-j",
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help=f"Number of videos to convert concurrently (default: {DEFAULT_WORKERS}).",
    )
    parser.add_argument(
        "--max-part-minutes",
        type=float,
        default=DEFAULT_MAX_PART_MINUTES,
        help=(
            f"Auto-split videos longer than this many minutes into even parts "
            f"(default: {int(DEFAULT_MAX_PART_MINUTES)}; set 0 to disable splitting)."
        ),
    )
    parser.add_argument(
        "--no-subtitles",
        action="store_true",
        help="Disable automatic English subtitle burn-in.",
    )
    parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="Only scan top-level input folder(s) without descending into subfolders.",
    )
    parser.add_argument(
        "--include-psp",
        action="store_true",
        help="Also include files whose names already end with '_psp' when scanning folders.",
    )
    parser.add_argument(
        "--progress-interval",
        type=float,
        default=PROGRESS_INTERVAL_SECONDS,
        help=f"Seconds between progress updates per worker (default: {PROGRESS_INTERVAL_SECONDS}).",
    )
    parser.add_argument(
        "--keep-original",
        action="store_true",
        help="Keep original input files instead of deleting them after conversion.",
    )
    parser.add_argument(
        "-r",
        "--resolution",
        choices=RESOLUTION_CHOICES,
        default=DEFAULT_RESOLUTION,
        type=str.lower,
        help=(
            "Target output resolution (default: psp). "
            "Options: psp (480x272), 480pw (854x480, 16:9), 480p (640x480, 4:3), "
            "480pd (720x480, NTSC DVD), 720p (960x720, 4:3), 720pw (1280x720, 16:9)."
        ),
    )
    parser.add_argument(
        "-a",
        "--aspect-ratio",
        choices=ASPECT_RATIO_CHOICES,
        default=None,
        type=str.lower,
        help=(
            "Optional aspect ratio override for 480p (16:9, 4:3, ntsc-dvd) "
            "or 720p (16:9, 4:3)."
        ),
    )
    parser.add_argument(
        "--scale-mode",
        choices=("pad", "crop", "stretch"),
        default="pad",
        help="How to fit video into the target resolution: pad (letterbox, default), crop, or stretch.",
    )
    parser.add_argument(
        "--profile",
        choices=("main", "baseline"),
        default="main",
        help="H.264 profile (default: main; use baseline for very old PSP firmware).",
    )
    parser.add_argument(
        "--crf",
        type=int,
        default=24,
        help="x264 constant rate factor quality (lower = higher quality, default: 24).",
    )
    parser.add_argument(
        "--video-bitrate",
        default=None,
        help="Optional target video bitrate (e.g., 768k). Overrides --crf if set.",
    )
    parser.add_argument(
        "--audio-bitrate",
        default="128k",
        help="AAC audio bitrate (default: 128k).",
    )
    parser.add_argument(
        "--preset",
        default="slow",
        choices=(
            "ultrafast",
            "superfast",
            "veryfast",
            "faster",
            "fast",
            "medium",
            "slow",
            "slower",
            "veryslow",
        ),
        help="x264 encoding speed/compression preset (default: slow).",
    )
    parser.add_argument(
        "-y",
        "--overwrite",
        action="store_true",
        help="Overwrite existing *_psp.mp4 files in the output directory.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)

    if args.workers < 1:
        log("Error: --workers must be at least 1.", error=True)
        return 1

    input_paths = args.inputs if args.inputs else [DEFAULT_INPUT_DIR]
    if not args.inputs:
        DEFAULT_INPUT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        resolved_resolution = resolve_resolution(args.resolution, args.aspect_ratio)
        res_w, res_h = get_resolution_dimensions(resolved_resolution)
        ffmpeg_bin = find_binary("ffmpeg")
        ffprobe_bin = find_binary("ffprobe")
        files = collect_input_files(
            input_paths, recursive=not args.no_recursive, include_psp=args.include_psp
        )
    except (FileNotFoundError, ValueError) as exc:
        log(f"Error: {exc}", error=True)
        return 1

    if not files:
        exts = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        log(f"No supported video files ({exts}) found.", error=True)
        return 1

    total = len(files)
    host_cpus = os.cpu_count() or 2
    requested_cpus = args.cpus if args.cpus is not None else detect_default_cpus()
    effective_cpus, worker_count, threads_per_worker = compute_resource_plan(
        requested_cpus, args.workers, total
    )
    delete_original = not args.keep_original
    burn_subtitles = not args.no_subtitles

    if args.cpus is not None and args.cpus > host_cpus:
        log(
            f"Note: Requested {args.cpus} CPUs, but this computer has {host_cpus}; "
            f"clamping to {effective_cpus} CPUs."
        )

    split_note = (
        f" | auto-split > {int(args.max_part_minutes)}m"
        if args.max_part_minutes > 0
        else ""
    )
    sub_note = " | burn eng subs" if burn_subtitles else ""
    log(
        f"Queued {total} video(s) | res={resolved_resolution} ({res_w}x{res_h}) | "
        f"CPUs: {effective_cpus}/{host_cpus} "
        f"({worker_count} worker(s) x {threads_per_worker} thread(s)){split_note}{sub_note} "
        f"-> output: {args.output_dir.expanduser().resolve()}"
    )

    batch_start = time.monotonic()

    def _run_job(index: int, input_file: Path, rel_subdir: Optional[Path]) -> List[Path]:
        display_name = str(rel_subdir / input_file.name) if rel_subdir else input_file.name
        label = f"[{index}/{total}] {display_name}"
        log(f"{label} | Starting...")
        job_start = time.monotonic()
        output_files = convert_video(
            input_file,
            output_dir=args.output_dir,
            relative_subdir=rel_subdir,
            resolution=resolved_resolution,
            scale_mode=args.scale_mode,
            profile=args.profile,
            crf=args.crf,
            video_bitrate=args.video_bitrate,
            audio_bitrate=args.audio_bitrate,
            preset=args.preset,
            threads=threads_per_worker,
            max_part_minutes=args.max_part_minutes,
            burn_subtitles=burn_subtitles,
            overwrite=args.overwrite,
            delete_original=delete_original,
            progress_label=label,
            progress_interval=args.progress_interval,
            ffmpeg_bin=ffmpeg_bin,
            ffprobe_bin=ffprobe_bin,
        )
        elapsed = time.monotonic() - job_start
        action = "moved to done & deleted original" if delete_original else "moved to done"
        names = ", ".join(p.name for p in output_files)
        log(f"{label} | 100.0% Done in {format_duration(elapsed)} ({action}) -> {names}")
        return output_files

    failures = 0
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        future_to_file = {
            executor.submit(_run_job, idx, file_path, rel_subdir): (idx, file_path)
            for idx, (file_path, rel_subdir) in enumerate(files, start=1)
        }
        for future in as_completed(future_to_file):
            idx, file_path = future_to_file[future]
            try:
                future.result()
            except Exception as exc:  # noqa: BLE001
                failures += 1
                log(f"[{idx}/{total}] Failed ({file_path.name}): {exc}", error=True)

    total_elapsed = time.monotonic() - batch_start
    if failures:
        log(
            f"\nCompleted with {failures} failure(s) out of {total} file(s) "
            f"in {format_duration(total_elapsed)}.",
            error=True,
        )
        return 1

    log(f"\nAll done! Converted {total} file(s) in {format_duration(total_elapsed)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
