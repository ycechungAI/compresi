"""One audio file end to end (spec §8.9, §9, §12). Runs in a worker."""

import logging
import os
import time
import uuid
from pathlib import Path

from audioconvert import audio_io
from audioconvert.config import EFFORT_PROFILES, Settings
from audioconvert.encode.lame import cbr128_bytes_est, encode_file
from audioconvert.encode.optimizer import optimize
from audioconvert.errors import ProbeError
from audioconvert.models import (
    REFERENCE_PARAMS,
    Classification,
    FileResult,
    ProbeInfo,
    SourceFile,
    Status,
)
from audioconvert.post.art import extract_art, shrink_art
from audioconvert.post.repack import repack
from audioconvert.post.tags import read_tags, write_tags
from audioconvert.quality.analysis import analyze
from audioconvert.validate.decoders import validate_mp3

log = logging.getLogger(__name__)


def _lossless_mp3_path(
    source: SourceFile, probe: ProbeInfo, settings: Settings, work_dir: Path, out_path: Path
) -> FileResult:
    """Spec §9.2: strip tags, keep MPEG frames byte-identical, validate."""
    import shutil

    from mutagen import File

    started = time.perf_counter()
    tmp = work_dir / f"{uuid.uuid4().hex}.mp3"
    shutil.copyfile(source.path, tmp)
    try:
        audio = File(tmp)
        if audio is not None and audio.tags is not None:
            audio.delete()
        try:
            from mutagen.apev2 import APEv2

            APEv2(tmp).delete()
        except Exception:
            pass
    except Exception:
        pass
    if settings.use_repack:
        repack(tmp, work_dir)
    tags = read_tags(source.path, probe)
    art = extract_art(source.path)
    if settings.art == "shrink" and art:
        art = shrink_art(art, max_px=settings.art_max_px, max_bytes=settings.art_max_bytes)
    elif settings.art == "drop":
        art = None
    write_tags(tmp, tags, art, settings.tags)
    report = validate_mp3(
        tmp, expected_channels=probe.channels, expected_samples=round(probe.duration_s * 44_100)
    )
    if not report.ok or tmp.stat().st_size >= source.size_bytes:
        tmp.unlink(missing_ok=True)
        shutil.copyfile(source.path, out_path)
        return FileResult(
            source,
            Status.MP3_PASSTHROUGH,
            probe,
            None,
            out_path,
            out_path.stat().st_size,
            None,
            None,
            None,
            None,
            None,
            time.perf_counter() - started,
        )
    os.replace(tmp, out_path)
    return FileResult(
        source,
        Status.MP3_OPTIMIZED,
        probe,
        None,
        out_path,
        out_path.stat().st_size,
        None,
        None,
        None,
        None,
        None,
        time.perf_counter() - started,
    )


def process_file(
    source: SourceFile,
    probe: ProbeInfo,
    classification: Classification,
    settings: Settings,
    work_dir: Path,
) -> FileResult:
    started = time.perf_counter()
    work_dir.mkdir(parents=True, exist_ok=True)
    channels = 1 if probe.channels == 1 else 2
    # work_dir is OUT/.audioconvert/tmp: outputs belong in OUT, not in the state folder.
    out_path = work_dir.parent.parent / source.rel_path.with_suffix(".mp3")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        reencode_above = (
            min(settings.mp3_reencode_above_kbps, 64)
            if settings.effort == "max"
            else settings.mp3_reencode_above_kbps
        )
        if (
            probe.codec_name == "mp3"
            and probe.bit_rate_bps
            and (probe.bit_rate_bps / 1000 <= reencode_above)
        ):
            return _lossless_mp3_path(source, probe, settings, work_dir, out_path)

        tmp = work_dir / f"{uuid.uuid4().hex}.mp3"
        analysis = analyze(source.path, probe)
        result = optimize(source.path, probe, analysis, settings, EFFORT_PROFILES[settings.effort])
        params = result.chosen
        n_samples = analysis.n_samples or round(probe.duration_s * 44_100)
        out_channels = 1 if params.channel_mode == "m" else channels
        mono_from_stereo = out_channels == 1 and probe.channels > 1
        encode_file(
            source.path,
            tmp,
            params,
            channels_out=out_channels,
            mono_from_stereo=mono_from_stereo,
            duration_s=probe.duration_s,
        )
        est = (
            cbr128_bytes_est(n_samples) // 2
            if settings.effort == "max"
            else cbr128_bytes_est(n_samples)
        )
        ref_fallback = result.reference.params if settings.effort == "max" else REFERENCE_PARAMS
        ref_channels = 1 if ref_fallback.channel_mode == "m" else channels
        ref_mono_from_stereo = ref_channels == 1 and probe.channels > 1
        audio_bytes = tmp.stat().st_size
        if params != ref_fallback and audio_bytes >= est:
            out_channels = ref_channels
            mono_from_stereo = ref_mono_from_stereo
            encode_file(
                source.path,
                tmp,
                ref_fallback,
                channels_out=out_channels,
                mono_from_stereo=mono_from_stereo,
                duration_s=probe.duration_s,
            )
            audio_bytes = tmp.stat().st_size
        if settings.use_repack:
            repack(tmp, work_dir)
        tags = read_tags(source.path, probe)
        art = extract_art(source.path)
        if settings.art == "shrink" and art:
            art = shrink_art(art, max_px=settings.art_max_px, max_bytes=settings.art_max_bytes)
        elif settings.art == "drop":
            art = None
        write_tags(tmp, tags, art, settings.tags)
        head = audio_io.decode_pcm(
            source.path,
            dur_s=1.0,
            channels_out=out_channels,
            mono_from_stereo=mono_from_stereo,
        )
        validation = validate_mp3(
            tmp, expected_channels=out_channels, expected_samples=n_samples, src_head_pcm=head
        )
        if not validation.ok:
            out_channels = ref_channels
            mono_from_stereo = ref_mono_from_stereo
            encode_file(
                source.path,
                tmp,
                ref_fallback,
                channels_out=out_channels,
                mono_from_stereo=mono_from_stereo,
                duration_s=probe.duration_s,
            )
            write_tags(tmp, tags, art, settings.tags)
            head = audio_io.decode_pcm(
                source.path,
                dur_s=1.0,
                channels_out=out_channels,
                mono_from_stereo=mono_from_stereo,
            )
            validation = validate_mp3(
                tmp, expected_channels=out_channels, expected_samples=n_samples, src_head_pcm=head
            )
            if not validation.ok:
                tmp.unlink(missing_ok=True)
                return FileResult(
                    source,
                    Status.ERROR,
                    probe,
                    classification,
                    None,
                    None,
                    None,
                    None,
                    None,
                    validation,
                    "validation_failed",
                    time.perf_counter() - started,
                )
        if probe.codec_name == "mp3" and tmp.stat().st_size >= source.size_bytes:
            import shutil

            tmp.unlink(missing_ok=True)
            shutil.copyfile(source.path, out_path)
            return FileResult(
                source,
                Status.MP3_PASSTHROUGH,
                probe,
                classification,
                out_path,
                out_path.stat().st_size,
                None,
                est,
                result,
                validation,
                None,
                time.perf_counter() - started,
            )
        os.replace(tmp, out_path)
        return FileResult(
            source,
            Status.CONVERTED,
            probe,
            classification,
            out_path,
            out_path.stat().st_size,
            audio_bytes,
            est,
            result,
            validation,
            None,
            time.perf_counter() - started,
        )
    except ProbeError as exc:
        return FileResult(
            source,
            Status.SKIPPED_NOT_AUDIO,
            probe,
            classification,
            None,
            None,
            None,
            None,
            None,
            None,
            str(exc),
            time.perf_counter() - started,
        )
    except Exception as exc:
        log.debug("audio worker failed for %s", source.path, exc_info=True)
        return FileResult(
            source,
            Status.ERROR,
            probe,
            classification,
            None,
            None,
            None,
            None,
            None,
            None,
            f"{type(exc).__name__}: {exc}"[:300],
            time.perf_counter() - started,
        )
