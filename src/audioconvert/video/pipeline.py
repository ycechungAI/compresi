"""One video end to end, ported from convertpsp. Runs in a worker; never touches sources."""

import hashlib
import json
import logging
import math
import os
import shutil
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from audioconvert.config import Settings
from audioconvert.errors import MissingToolError, ProbeError, ToolError
from audioconvert.models import SourceFile, Status, VideoFileResult

log = logging.getLogger(__name__)

# Exact resolution presets from video/psp_converter.py
RESOLUTION_PRESETS: dict[str, tuple[int, int, str]] = {
    "psp": (480, 272, "PSP (480x272)"),
    "480pw": (854, 480, "480pw - Widescreen 16:9 (854x480)"),
    "480p": (640, 480, "480p - 4:3 (640x480)"),
    "480pd": (720, 480, "480pd - NTSC DVD (720x480)"),
    "720p": (960, 720, "720p - 4:3 (960x720)"),
    "720pw": (1280, 720, "720pw - Widescreen 16:9 (1280x720)"),
}

# Effort presets when --video-preset / --video-crf are not explicitly set.
# "normal" matches video/psp_converter.py defaults (preset="slow", crf=24).
_EFFORT_VIDEO: dict[str, tuple[str, int]] = {
    "fast": ("fast", 26),
    "normal": ("slow", 24),
    "max": ("slower", 26),
}

_TEXT_SUB_CODECS = frozenset(
    {"subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text", "sami", "microdvd", "mpl2"}
)
_IMAGE_SUB_CODECS = frozenset({"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub"})
_ENGLISH_CODES = frozenset({"eng", "en", "english"})

def _ffmpeg_full_candidates(name: str) -> tuple[Path, ...]:
    home = Path.home()
    return (
        home / "homebrew" / "opt" / "ffmpeg-full" / "bin" / name,
        Path(f"/opt/homebrew/opt/ffmpeg-full/bin/{name}"),
        Path(f"/usr/local/opt/ffmpeg-full/bin/{name}"),
    )


def _ffmpeg_fallback_candidates(name: str) -> tuple[Path, ...]:
    home = Path.home()
    return (
        home / "homebrew" / "bin" / name,
        Path(f"/opt/homebrew/bin/{name}"),
        Path(f"/usr/local/bin/{name}"),
        Path(f"/opt/local/bin/{name}"),
        home / ".local" / "bin" / name,
        home / "bin" / name,
    )


@dataclass(frozen=True, slots=True)
class SubtitleChoice:
    kind: str  # "external" | "embedded_text" | "embedded_image"
    path: Path | None = None
    stream_index: int | None = None
    subtitle_pos: int | None = None


@dataclass(frozen=True, slots=True)
class VideoProbe:
    duration_s: float
    has_audio: bool
    subtitles: tuple[dict[str, Any], ...]
    video_codec: str = ""
    video_profile: str = ""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def video_profile(settings: Settings) -> tuple[str, int]:
    """Return (ffmpeg_preset, crf) for the active effort and explicit overrides."""
    def_preset, def_crf = _EFFORT_VIDEO.get(settings.effort, _EFFORT_VIDEO["normal"])
    preset = settings.video_preset if settings.video_preset is not None else def_preset
    crf = settings.video_crf if settings.video_crf is not None else def_crf
    return preset, crf


def effective_max_part_minutes(settings: Settings) -> float:
    """Return auto-split threshold in minutes (120 for PSP, 0/off for 480p and 720p unless set)."""
    if settings.video_max_part_minutes is not None:
        return settings.video_max_part_minutes
    return 120.0 if settings.video_resolution == "psp" else 0.0


def resolve_h264_profile(requested: str, probe: VideoProbe) -> str:
    """Return 'main' or 'baseline', auto-detecting from source H.264 profile when 'auto'."""
    if requested in ("main", "baseline"):
        return requested
    if probe.video_codec == "h264" and "baseline" in probe.video_profile.lower():
        return "baseline"
    return "main"


def _find_binary(name: str) -> str:
    """Prefer Homebrew ffmpeg-full, then PATH, then standard Homebrew/user bin dirs."""
    for candidate in _ffmpeg_full_candidates(name):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    found = shutil.which(name)
    if found is not None:
        return found
    for candidate in _ffmpeg_fallback_candidates(name):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    raise MissingToolError(f"{name} not found (install ffmpeg or ffmpeg-full via Homebrew)")


def find_ffmpeg() -> str:
    """Prefer Homebrew ffmpeg-full (for libass subtitle burn-in), then PATH/Homebrew ffmpeg."""
    return _find_binary("ffmpeg")


def find_ffprobe() -> str:
    """Prefer Homebrew ffmpeg-full ffprobe, then PATH/Homebrew ffprobe."""
    return _find_binary("ffprobe")


def _strip_resolution_suffix(stem: str) -> str:
    lower = stem.lower()
    for res in sorted(RESOLUTION_PRESETS, key=len, reverse=True):
        suffix = f"_{res}"
        if lower.endswith(suffix):
            return stem[: -len(suffix)]
    return stem


def video_output_path(out_path: Path, resolution: str, part_index: int | None = None) -> Path:
    """Build output .mp4 path with optional _PartN and _{resolution} suffix (e.g. _psp, _480pw)."""
    base_stem = _strip_resolution_suffix(out_path.stem)
    res_key = resolution.strip().lower()
    if part_index is not None:
        stem = f"{base_stem}_Part{part_index}_{res_key}"
    else:
        stem = f"{base_stem}_{res_key}"
    return out_path.with_name(f"{stem}.mp4")


@lru_cache(maxsize=4)
def ffmpeg_has_libass(ffmpeg_bin: str) -> bool:
    """Return True if the ffmpeg binary includes the `subtitles` (libass) filter."""
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except OSError:
        return False
    return " subtitles " in res.stdout


def escape_filter_path(path: Path) -> str:
    """Escape a filesystem path for FFmpeg's libass subtitles filter."""
    s = str(path.resolve())
    for ch in ("\\", ":", "'", "[", "]", ",", ";"):
        s = s.replace(ch, "\\" + ch)
    return s


def probe_video(input_path: Path, ffprobe_bin: str) -> VideoProbe:
    """Probe a video file for real video streams, duration, audio, and subtitle streams."""
    try:
        res = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                (
                    "format=duration:"
                    "stream=index,codec_type,codec_name,profile,disposition:"
                    "stream_tags=language,title"
                ),
                "-of",
                "json",
                str(input_path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except OSError as exc:
        raise ToolError([ffprobe_bin, str(input_path)], None, f"ffprobe failed: {exc}") from exc
    if res.returncode != 0:
        raise ProbeError("not_video")
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError as exc:
        raise ProbeError("not_video") from exc

    streams: list[dict[str, Any]] = data.get("streams") or []
    has_video = False
    has_audio = False
    video_codec = ""
    video_profile_name = ""
    subtitles: list[dict[str, Any]] = []
    for st in streams:
        ctype = st.get("codec_type")
        disp = st.get("disposition") or {}
        if ctype == "video" and not disp.get("attached_pic"):
            if not has_video:
                video_codec = str(st.get("codec_name") or "").lower()
                video_profile_name = str(st.get("profile") or "")
            has_video = True
        elif ctype == "audio":
            has_audio = True
        elif ctype == "subtitle":
            subtitles.append(st)

    if not has_video:
        raise ProbeError("not_video")

    fmt = data.get("format") or {}
    raw_dur = fmt.get("duration")
    try:
        duration_s = float(raw_dur) if raw_dur is not None else 0.0
    except (TypeError, ValueError):
        duration_s = 0.0
    if not math.isfinite(duration_s) or duration_s < 0:
        duration_s = 0.0

    return VideoProbe(
        duration_s=duration_s,
        has_audio=has_audio,
        subtitles=tuple(subtitles),
        video_codec=video_codec,
        video_profile=video_profile_name,
    )


def select_subtitle(
    input_path: Path, subtitles: tuple[dict[str, Any], ...]
) -> SubtitleChoice | None:
    """Select an external (.ass/.srt) or embedded English subtitle track (matches convertpsp)."""
    stem = input_path.stem
    parent = input_path.parent
    for ext in (".ass", ".srt"):
        for candidate in (
            parent / f"{stem}{ext}",
            parent / f"{stem}.en{ext}",
            parent / f"{stem}.eng{ext}",
        ):
            if candidate.is_file():
                return SubtitleChoice(kind="external", path=candidate)

    if not subtitles:
        return None

    def _is_english(st: dict[str, Any]) -> bool:
        tags = {str(k).lower(): str(v).lower() for k, v in (st.get("tags") or {}).items()}
        lang = tags.get("language", "")
        title = tags.get("title", "")
        return lang in _ENGLISH_CODES or "english" in title

    def _is_forced_or_signs(st: dict[str, Any]) -> bool:
        disp = st.get("disposition") or {}
        tags = {str(k).lower(): str(v).lower() for k, v in (st.get("tags") or {}).items()}
        title = tags.get("title", "")
        return bool(disp.get("forced")) or "sign" in title or "song" in title

    # Prefer non-forced English text, then any English text, then English image, then default.
    ranked: list[tuple[int, int, dict[str, Any]]] = []
    for sub_pos, st in enumerate(subtitles):
        codec = str(st.get("codec_name", "")).lower()
        is_text = codec in _TEXT_SUB_CODECS
        is_img = codec in _IMAGE_SUB_CODECS
        if not (is_text or is_img):
            continue
        eng = _is_english(st)
        forced = _is_forced_or_signs(st)
        default = bool((st.get("disposition") or {}).get("default"))
        if eng and is_text and not forced:
            pri = 0
        elif eng and is_text:
            pri = 1
        elif eng and is_img and not forced:
            pri = 2
        elif eng and is_img:
            pri = 3
        elif default and is_text:
            pri = 4
        elif default and is_img:
            pri = 5
        else:
            continue
        ranked.append((pri, sub_pos, st))

    if not ranked:
        return None
    ranked.sort(key=lambda item: (item[0], item[1]))
    _, sub_pos, chosen = ranked[0]
    codec = str(chosen.get("codec_name", "")).lower()
    kind = "embedded_text" if codec in _TEXT_SUB_CODECS else "embedded_image"
    return SubtitleChoice(
        kind=kind,
        stream_index=int(chosen["index"]),
        subtitle_pos=sub_pos,
    )


def build_scale_filter(width: int, height: int, scale_mode: str) -> str:
    """Build the FFmpeg video scaling filter matching convertpsp."""
    if scale_mode == "crop":
        return (
            f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={width}:{height},setsar=1"
        )
    if scale_mode == "stretch":
        return f"scale={width}:{height}:flags=lanczos,setsar=1"
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,setsar=1"
    )


def compute_parts(duration_s: float, max_part_minutes: float) -> list[tuple[float, float | None]]:
    """Return list of (start_s, part_duration_s | None) segments for splitting."""
    if max_part_minutes <= 0 or duration_s <= max_part_minutes * 60.0 + 1.0:
        return [(0.0, None)]
    max_s = max_part_minutes * 60.0
    num_parts = math.ceil(duration_s / max_s)
    part_len = duration_s / num_parts
    return [(i * part_len, part_len) for i in range(num_parts)]


def build_ffmpeg_command(
    input_path: Path,
    output_path: Path,
    *,
    ffmpeg_bin: str,
    width: int,
    height: int,
    scale_mode: str,
    profile: str,
    crf: int,
    preset: str,
    audio_bitrate: str,
    has_audio: bool,
    subtitle: SubtitleChoice | None,
    has_libass: bool,
    threads: int | None = None,
    start_s: float = 0.0,
    part_duration_s: float | None = None,
    progress_pipe: bool = False,
) -> list[str]:
    """Construct the exact convertpsp FFmpeg H.264/AAC MP4 encoding command."""
    cmd: list[str] = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error"]
    if progress_pipe:
        cmd.extend(["-nostats", "-progress", "pipe:1"])
    if start_s > 0:
        cmd.extend(["-ss", f"{start_s:.3f}"])
    cmd.extend(["-i", str(input_path)])
    if part_duration_s is not None:
        cmd.extend(["-t", f"{part_duration_s:.3f}"])

    scale_vf = build_scale_filter(width, height, scale_mode)

    if (
        subtitle is not None
        and subtitle.kind == "embedded_image"
        and subtitle.stream_index is not None
    ):
        fc = (
            f"[0:v:0]{scale_vf}[base];"
            f"[0:{subtitle.stream_index}]"
            f"scale={width}:{height}:force_original_aspect_ratio=decrease[sub];"
            f"[base][sub]overlay=(W-w)/2:(H-h)/2[vout]"
        )
        cmd.extend(["-filter_complex", fc, "-map", "[vout]"])
    else:
        vf = scale_vf
        if subtitle is not None and has_libass:
            if subtitle.kind == "external" and subtitle.path is not None:
                vf = f"{scale_vf},subtitles='{escape_filter_path(subtitle.path)}'"
            elif subtitle.kind == "embedded_text" and subtitle.subtitle_pos is not None:
                escaped = escape_filter_path(input_path)
                vf = f"{scale_vf},subtitles='{escaped}':si={subtitle.subtitle_pos}"
        cmd.extend(["-map", "0:v:0", "-vf", vf])

    if has_audio:
        cmd.extend(
            [
                "-map",
                "0:a:0?",
                "-c:a",
                "aac",
                "-b:a",
                audio_bitrate,
                "-ac",
                "2",
                "-ar",
                "48000",
            ]
        )
    else:
        cmd.append("-an")

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-profile:v",
            profile,
            "-level:v",
            "3.0",
            "-pix_fmt",
            "yuv420p",
            "-g",
            "250",
            "-bf",
            "0" if profile == "baseline" else "2",
            "-refs",
            "2",
            "-preset",
            preset,
            "-crf",
            str(crf),
        ]
    )
    if threads is not None and threads > 0:
        cmd.extend(["-threads", str(threads)])
    cmd.extend(["-movflags", "+faststart", "-f", "mp4", str(output_path)])
    return cmd


def _format_eta(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs:
        return f"{hrs:d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def run_ffmpeg(cmd: list[str], *, duration_s: float = 0.0, label: str = "") -> None:
    """Execute FFmpeg with live -progress pipe:1 updates and raise ToolError on failure."""
    if "pipe:1" not in cmd or duration_s <= 0:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            err = res.stderr.strip() or f"ffmpeg exited with code {res.returncode}"
            raise ToolError(cmd, res.returncode, err[:300])
        return

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    started = time.monotonic()
    last_emit = 0.0
    out_time_s = 0.0
    speed_str = ""
    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.strip()
        if line.startswith("out_time_us="):
            val = line.split("=", 1)[1]
            if val.isdigit():
                out_time_s = int(val) / 1_000_000.0
        elif line.startswith("out_time_ms=") and out_time_s == 0.0:
            val = line.split("=", 1)[1]
            if val.isdigit():
                out_time_s = int(val) / 1_000_000.0
        elif line.startswith("speed="):
            speed_str = line.split("=", 1)[1].strip()
        elif line.startswith("progress="):
            now = time.monotonic()
            if now - last_emit >= 2.0 or line == "progress=end":
                pct = (
                    100.0
                    if line == "progress=end"
                    else (min(99.9, (out_time_s / duration_s) * 100.0) if duration_s > 0 else 0.0)
                )
                elapsed = now - started
                eta_part = ""
                if 1.0 <= pct < 100.0 and elapsed > 0.5:
                    eta_s = elapsed * (100.0 - pct) / pct
                    eta_part = f" ETA {_format_eta(eta_s)}"
                spd_part = f" ({speed_str})" if speed_str and speed_str != "N/A" else ""
                msg = f"[progress] {label or 'Encoding'} — {pct:.1f}%{spd_part}{eta_part}\n"
                sys.stderr.write(msg)
                sys.stderr.flush()
                last_emit = now
    stderr_text = proc.stderr.read() if proc.stderr is not None else ""
    code = proc.wait()
    if code != 0:
        err = stderr_text.strip() or f"ffmpeg exited with code {code}"
        raise ToolError(cmd, code, err[:300])


def process_video(
    source: SourceFile,
    out_path: Path,
    settings: Settings,
    work_dir: Path,
) -> VideoFileResult:
    """Convert one video to H.264/AAC MP4 using convertpsp presets; never modifies source."""
    started = time.perf_counter()
    work_dir.mkdir(parents=True, exist_ok=True)
    digest_before = _sha256(source.path)

    res_key = settings.video_resolution
    if res_key not in RESOLUTION_PRESETS:
        return VideoFileResult(
            source,
            Status.ERROR,
            res_key,
            0,
            None,
            None,
            f"Unknown video resolution preset: {res_key}",
            time.perf_counter() - started,
        )
    width, height, _ = RESOLUTION_PRESETS[res_key]
    preset, crf = video_profile(settings)

    base_out = video_output_path(out_path, res_key)
    if base_out == source.path and not settings.overwrite:
        base_out = base_out.with_name(f"{base_out.stem}_converted.mp4")

    tmp_files: list[Path] = []
    try:
        ffmpeg_bin = find_ffmpeg()
        ffprobe_bin = find_ffprobe()
        info = probe_video(source.path, ffprobe_bin)
        subtitle = (
            select_subtitle(source.path, info.subtitles)
            if settings.video_burn_subtitles
            else None
        )
        has_libass = ffmpeg_has_libass(ffmpeg_bin) if subtitle is not None else False
        if subtitle is not None and subtitle.kind != "embedded_image" and not has_libass:
            log.warning(
                "ffmpeg at %s lacks libass; skipping subtitle burn-in for %s",
                ffmpeg_bin,
                source.rel_path.as_posix(),
            )
            subtitle = None

        h264_profile = resolve_h264_profile(settings.video_profile, info)
        parts = compute_parts(info.duration_s, effective_max_part_minutes(settings))
        total_out_bytes = 0
        first_final: Path | None = None
        base_out.parent.mkdir(parents=True, exist_ok=True)

        for idx, (start_s, part_dur_s) in enumerate(parts, start=1):
            final = (
                base_out
                if len(parts) == 1
                else video_output_path(out_path, res_key, part_index=idx)
            )
            tmp = work_dir / f"{uuid.uuid4().hex}_part{idx}.mp4"
            tmp_files.append(tmp)
            part_label = (
                source.rel_path.name
                if len(parts) == 1
                else f"{source.rel_path.name} (part {idx}/{len(parts)})"
            )
            expected_dur = part_dur_s if part_dur_s is not None else info.duration_s
            cmd = build_ffmpeg_command(
                source.path,
                tmp,
                ffmpeg_bin=ffmpeg_bin,
                width=width,
                height=height,
                scale_mode=settings.video_scale_mode,
                profile=h264_profile,
                crf=crf,
                preset=preset,
                audio_bitrate=settings.video_audio_bitrate,
                has_audio=info.has_audio,
                subtitle=subtitle,
                has_libass=has_libass,
                threads=settings.video_threads,
                start_s=start_s,
                part_duration_s=part_dur_s,
                progress_pipe=expected_dur > 0,
            )
            run_ffmpeg(cmd, duration_s=expected_dur, label=part_label)
            os.replace(tmp, final)
            if first_final is None:
                first_final = final
            total_out_bytes += final.stat().st_size

        if _sha256(source.path) != digest_before:
            raise RuntimeError("source changed during video processing (invariant 1)")

        return VideoFileResult(
            source,
            Status.VIDEO_COMPRESSED,
            res_key,
            len(parts),
            first_final,
            total_out_bytes,
            None,
            time.perf_counter() - started,
        )
    except ProbeError as exc:
        for tmp in tmp_files:
            tmp.unlink(missing_ok=True)
        return VideoFileResult(
            source,
            Status.SKIPPED_NOT_VIDEO,
            res_key,
            0,
            None,
            None,
            str(exc),
            time.perf_counter() - started,
        )
    except Exception as exc:
        for tmp in tmp_files:
            tmp.unlink(missing_ok=True)
        log.debug("Video worker failed for %s", source.path, exc_info=True)
        return VideoFileResult(
            source,
            Status.ERROR,
            res_key,
            0,
            None,
            None,
            f"{type(exc).__name__}: {exc}"[:300],
            time.perf_counter() - started,
        )
