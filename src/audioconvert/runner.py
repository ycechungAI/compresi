"""Batch orchestration (spec §5.1, §13). v0.2 runs the image pass first."""

import logging
import multiprocessing
import os
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path

from audioconvert.classify import classify_files
from audioconvert.config import Settings
from audioconvert.discovery import (
    AUDIO_EXTS,
    IMAGE_EXTS,
    PDF_EXTS,
    VIDEO_CONVERT_EXTS,
    VIDEO_EXTS,
    DiscoveryStats,
    discover,
)
from audioconvert.image.pipeline import process_image
from audioconvert.manifest import ImageManifest
from audioconvert.models import (
    Classification,
    Decision,
    FileResult,
    ImageFileResult,
    PdfFileResult,
    ProbeInfo,
    SourceFile,
    Status,
    VideoFileResult,
)
from audioconvert.pdf.pipeline import ensure_pdf_helper, process_pdf
from audioconvert.pipeline import process_file
from audioconvert.video.pipeline import process_video

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RunSummary:
    """Results of one run: images, PDFs, audio, then videos (spec §15)."""

    images: tuple[ImageFileResult, ...]
    audio: tuple[FileResult, ...] = ()
    pdfs: tuple[PdfFileResult, ...] = ()
    videos: tuple[VideoFileResult, ...] = ()
    ignored_by_extension: int = 0


def _init_worker() -> None:
    """Workers import neither torch nor visqol; keep BLAS/numba single-threaded (§13)."""
    for name in ("OMP_NUM_THREADS", "NUMBA_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ[name] = "1"


def _image_task(
    source: SourceFile, out_path: Path, settings: Settings, work_dir: Path
) -> ImageFileResult:
    return process_image(source, out_path, settings, work_dir)


def _audio_task(
    source: SourceFile,
    probe: ProbeInfo,
    verdict: Classification,
    settings: Settings,
    work_dir: Path,
) -> FileResult:
    return process_file(source, probe, verdict, settings, work_dir)


def _pdf_task(
    source: SourceFile,
    out_path: Path,
    settings: Settings,
    work_dir: Path,
    helper_bin: Path | None,
) -> PdfFileResult:
    return process_pdf(source, out_path, settings, work_dir, helper_bin=helper_bin)


def _video_task(
    source: SourceFile,
    out_path: Path,
    settings: Settings,
    work_dir: Path,
) -> VideoFileResult:
    return process_video(source, out_path, settings, work_dir)


def _is_image(source: SourceFile) -> bool:
    return source.path.suffix.lower().lstrip(".") in IMAGE_EXTS


def _is_pdf(source: SourceFile) -> bool:
    return source.path.suffix.lower().lstrip(".") in PDF_EXTS


def _is_video(source: SourceFile) -> bool:
    return source.path.suffix.lower().lstrip(".") in VIDEO_CONVERT_EXTS


def _output_for(source: SourceFile, out_root: Path) -> Path:
    return out_root / source.rel_path


def _fmt_bytes(size: int) -> str:
    if size >= 1_000_000:
        return f"{size / 1_000_000:.2f} MB"
    if size >= 1_000:
        return f"{size / 1_000:.1f} KB"
    return f"{size} B"


def _log_image_result(result: ImageFileResult, done: int, total: int) -> None:
    name = result.source.rel_path.as_posix()
    if result.status is Status.ERROR:
        log.error("[fail] [image %d/%d] %s — %s", done, total, name, result.error or "error")
    elif result.out_bytes is not None:
        log.info(
            "[ok] [image %d/%d] %s — %s (%s -> %s, %.1fs)",
            done,
            total,
            name,
            result.status.value,
            _fmt_bytes(result.source.size_bytes),
            _fmt_bytes(result.out_bytes),
            result.elapsed_s,
        )
    else:
        log.info("[ok] [image %d/%d] %s — %s", done, total, name, result.status.value)


def _log_pdf_result(result: PdfFileResult, done: int, total: int) -> None:
    name = result.source.rel_path.as_posix()
    if result.status is Status.ERROR:
        log.error("[fail] [pdf %d/%d] %s — %s", done, total, name, result.error or "error")
    elif result.out_bytes is not None:
        log.info(
            "[ok] [pdf %d/%d] %s — %s (%s -> %s, %.1fs)",
            done,
            total,
            name,
            result.status.value,
            _fmt_bytes(result.source.size_bytes),
            _fmt_bytes(result.out_bytes),
            result.elapsed_s,
        )
    else:
        log.info("[ok] [pdf %d/%d] %s — %s", done, total, name, result.status.value)


def _log_audio_result(result: FileResult, done: int, total: int) -> None:
    name = result.source.rel_path.as_posix()
    if result.status is Status.ERROR:
        log.error("[fail] [audio %d/%d] %s — %s", done, total, name, result.error or "error")
    elif result.out_bytes is not None:
        log.info(
            "[ok] [audio %d/%d] %s — %s (%s -> %s, %.1fs)",
            done,
            total,
            name,
            result.status.value,
            _fmt_bytes(result.source.size_bytes),
            _fmt_bytes(result.out_bytes),
            result.elapsed_s,
        )
    else:
        log.info("[ok] [audio %d/%d] %s — %s", done, total, name, result.status.value)


def _log_video_result(result: VideoFileResult, done: int, total: int) -> None:
    name = result.source.rel_path.as_posix()
    if result.status is Status.ERROR:
        log.error("[fail] [video %d/%d] %s — %s", done, total, name, result.error or "error")
    elif result.out_bytes is not None:
        parts_note = f", {result.parts} parts" if result.parts > 1 else ""
        log.info(
            "[ok] [video %d/%d] %s — %s [%s%s] (%s -> %s, %.1fs)",
            done,
            total,
            name,
            result.status.value,
            result.resolution,
            parts_note,
            _fmt_bytes(result.source.size_bytes),
            _fmt_bytes(result.out_bytes),
            result.elapsed_s,
        )
    else:
        log.info("[ok] [video %d/%d] %s — %s", done, total, name, result.status.value)


def run_convert(input_path: Path, output_path: Path, settings: Settings) -> RunSummary:
    """Discover, route and process. Order: images, PDFs, audio, then videos."""
    root = input_path.resolve()
    out_root = output_path.resolve()
    stats = DiscoveryStats()
    exclude = (out_root,) if out_root == root or root in out_root.parents else ()
    files = list(
        discover(
            root,
            recursive=settings.recursive,
            follow_symlinks=settings.follow_symlinks,
            probe_all=settings.probe_all,
            include_video=settings.include_video,
            exclude=exclude,
            stats=stats,
            media=settings.media,
        )
    )
    if settings.media == "video":
        images: list[SourceFile] = []
        pdfs: list[SourceFile] = []
        audio: list[SourceFile] = []
        videos = list(files)
    else:
        images = [f for f in files if _is_image(f)]
        pdfs = [f for f in files if _is_pdf(f)]
        videos = [f for f in files if settings.media == "auto" and _is_video(f)]
        video_paths = {f.path for f in videos}
        audio = [
            f
            for f in files
            if not _is_image(f)
            and not _is_pdf(f)
            and f.path not in video_paths
            and f.path.suffix.lower().lstrip(".") in AUDIO_EXTS | VIDEO_EXTS
        ]
    log.info(
        "[stage] Discovered %d image(s), %d PDF(s), %d audio file(s), %d video(s) "
        "(%d ignored by extension)",
        len(images),
        len(pdfs),
        len(audio),
        len(videos),
        stats.ignored_by_extension,
    )
    results: list[ImageFileResult] = []
    pdf_results: list[PdfFileResult] = []
    audio_results: list[FileResult] = []
    video_results: list[VideoFileResult] = []
    work_dir = out_root / ".audioconvert" / "tmp"
    work_dir.mkdir(parents=True, exist_ok=True)
    manifest = ImageManifest(out_root / ".audioconvert" / "manifest.sqlite")
    try:
        # Stage B1: images (upserted incrementally so pause/resume never loses completed work).
        tasks: list[tuple[Path, SourceFile]] = []
        for src in sorted(images, key=lambda s: s.path):
            cached = None if settings.force else manifest.up_to_date(src, settings)
            if cached is not None:
                out, size = cached
                log.info(
                    "[ok] [image] %s — skipped_up_to_date (%s)",
                    src.rel_path.as_posix(),
                    _fmt_bytes(size),
                )
                results.append(
                    ImageFileResult(
                        src, Status.SKIPPED_UP_TO_DATE, None, None, None, out, size, None, 0.0
                    )
                )
            else:
                tasks.append((_output_for(src, out_root), src))
        if images:
            log.info(
                "[stage] Images: %d to process, %d up-to-date (effort=%s, jobs=%d)",
                len(tasks),
                len(results),
                settings.effort,
                settings.jobs,
            )
        total_img = len(tasks)
        if settings.jobs <= 1 or len(tasks) <= 1:
            for idx, (out_path, src) in enumerate(tasks, start=1):
                log.info(
                    "[running] [image %d/%d] %s (%s)",
                    idx,
                    total_img,
                    src.rel_path.as_posix(),
                    _fmt_bytes(src.size_bytes),
                )
                res = _image_task(src, out_path, settings, work_dir)
                manifest.upsert(res, settings)
                _log_image_result(res, idx, total_img)
                results.append(res)
        else:
            with ProcessPoolExecutor(
                max_workers=settings.jobs,
                mp_context=multiprocessing.get_context("spawn"),
                initializer=_init_worker,
            ) as pool:
                pending_img: set[Future[ImageFileResult]] = set()
                task_iter = iter(enumerate(tasks, start=1))
                done_img = 0
                while True:
                    while len(pending_img) < settings.jobs:
                        nxt = next(task_iter, None)
                        if nxt is None:
                            break
                        idx, (out_path, src) = nxt
                        log.info(
                            "[running] [image %d/%d] %s (%s)",
                            idx,
                            total_img,
                            src.rel_path.as_posix(),
                            _fmt_bytes(src.size_bytes),
                        )
                        pending_img.add(pool.submit(_image_task, src, out_path, settings, work_dir))
                    if not pending_img:
                        break
                    completed_img, pending_img = wait(pending_img, return_when=FIRST_COMPLETED)
                    for future in completed_img:
                        done_img += 1
                        res = future.result()
                        manifest.upsert(res, settings)
                        _log_image_result(res, done_img, total_img)
                        results.append(res)

        # Stage B2: PDFs (after images, before audio).
        if pdfs and settings.media in ("pdf", "auto"):
            pdf_tasks: list[tuple[Path, SourceFile]] = []
            for src in sorted(pdfs, key=lambda s: s.path):
                cached_pdf = None if settings.force else manifest.pdf_up_to_date(src, settings)
                if cached_pdf is not None:
                    out, size = cached_pdf
                    log.info(
                        "[ok] [pdf] %s — skipped_up_to_date (%s)",
                        src.rel_path.as_posix(),
                        _fmt_bytes(size),
                    )
                    pdf_results.append(
                        PdfFileResult(
                            src, Status.SKIPPED_UP_TO_DATE, None, None, out, size, None, 0.0
                        )
                    )
                else:
                    pdf_tasks.append((_output_for(src, out_root), src))
            log.info(
                "[stage] PDFs: %d to process, %d up-to-date (effort=%s, jobs=%d)",
                len(pdf_tasks),
                len(pdf_results),
                settings.effort,
                settings.jobs,
            )
            if pdf_tasks:
                helper_bin = ensure_pdf_helper(work_dir)
                total_pdf = len(pdf_tasks)
                if settings.jobs <= 1 or total_pdf <= 1:
                    for idx, (out_path, src) in enumerate(pdf_tasks, start=1):
                        log.info(
                            "[running] [pdf %d/%d] %s (%s)",
                            idx,
                            total_pdf,
                            src.rel_path.as_posix(),
                            _fmt_bytes(src.size_bytes),
                        )
                        pres = _pdf_task(src, out_path, settings, work_dir, helper_bin)
                        manifest.upsert_pdf(pres, settings)
                        _log_pdf_result(pres, idx, total_pdf)
                        pdf_results.append(pres)
                else:
                    with ProcessPoolExecutor(
                        max_workers=settings.jobs,
                        mp_context=multiprocessing.get_context("spawn"),
                        initializer=_init_worker,
                    ) as pool:
                        pending_pdf: set[Future[PdfFileResult]] = set()
                        pdf_iter = iter(enumerate(pdf_tasks, start=1))
                        done_pdf = 0
                        while True:
                            while len(pending_pdf) < settings.jobs:
                                nxt_pdf = next(pdf_iter, None)
                                if nxt_pdf is None:
                                    break
                                idx, (out_path, src) = nxt_pdf
                                log.info(
                                    "[running] [pdf %d/%d] %s (%s)",
                                    idx,
                                    total_pdf,
                                    src.rel_path.as_posix(),
                                    _fmt_bytes(src.size_bytes),
                                )
                                pending_pdf.add(
                                    pool.submit(
                                        _pdf_task, src, out_path, settings, work_dir, helper_bin
                                    )
                                )
                            if not pending_pdf:
                                break
                            completed_pdf, pending_pdf = wait(
                                pending_pdf, return_when=FIRST_COMPLETED
                            )
                            for pdf_future in completed_pdf:
                                done_pdf += 1
                                pres = pdf_future.result()
                                manifest.upsert_pdf(pres, settings)
                                _log_pdf_result(pres, done_pdf, total_pdf)
                                pdf_results.append(pres)

        # Stage B3: audio (only after images and PDFs have finished, spec §5.1).
        if audio and settings.media in ("audio", "auto"):
            from audioconvert import probe as audio_probe

            audio_pending: list[SourceFile] = []
            for src in sorted(audio, key=lambda s: s.path):
                cached_aud = None if settings.force else manifest.audio_up_to_date(src, settings)
                if cached_aud is not None:
                    out, size = cached_aud
                    log.info(
                        "[ok] [audio] %s — skipped_up_to_date (%s)",
                        src.rel_path.as_posix(),
                        _fmt_bytes(size),
                    )
                    audio_results.append(
                        FileResult(
                            src,
                            Status.SKIPPED_UP_TO_DATE,
                            None,
                            None,
                            out,
                            size,
                            None,
                            None,
                            None,
                            None,
                            None,
                            0.0,
                        )
                    )
                else:
                    audio_pending.append(src)

            if audio_pending:
                log.info(
                    "[stage] Audio: probing %d file(s) (%d up-to-date)...",
                    len(audio_pending),
                    len(audio_results),
                )
                probes: dict[Path, ProbeInfo] = {}
                for src in audio_pending:
                    try:
                        probes[src.path] = audio_probe.probe(src.path)
                    except Exception:
                        log.info(
                            "[ok] [audio] %s — skipped_not_audio (probe_failed)",
                            src.rel_path.as_posix(),
                        )
                        audio_results.append(
                            FileResult(
                                src,
                                Status.SKIPPED_NOT_AUDIO,
                                None,
                                None,
                                None,
                                None,
                                None,
                                None,
                                None,
                                None,
                                "probe_failed",
                                0.0,
                            )
                        )
                valid = [s for s in audio_pending if s.path in probes]
                if valid:
                    gate_label = "force-music" if settings.force_music else settings.classifier
                    log.info(
                        "[stage] Audio: classifying %d file(s) with %s gate...",
                        len(valid),
                        gate_label,
                    )
                    verdicts = classify_files(valid, settings, probes=probes)
                    audio_tasks: list[tuple[SourceFile, ProbeInfo, Classification]] = []
                    for src in valid:
                        verdict = verdicts[src.path]
                        if isinstance(verdict, Status):
                            log.info("[ok] [audio] %s — %s", src.rel_path.as_posix(), verdict.value)
                            audio_results.append(
                                FileResult(
                                    src,
                                    verdict,
                                    probes[src.path],
                                    None,
                                    None,
                                    None,
                                    None,
                                    None,
                                    None,
                                    None,
                                    None,
                                    0.0,
                                )
                            )
                        elif verdict is not None and (
                            verdict.decision is Decision.MUSIC
                            or (
                                verdict.decision is Decision.UNCERTAIN
                                and settings.uncertain_policy == "convert"
                            )
                        ):
                            audio_tasks.append((src, probes[src.path], verdict))
                        else:
                            status = (
                                Status.SKIPPED_NOT_MUSIC
                                if verdict.decision is Decision.NOT_MUSIC
                                else Status.SKIPPED_UNCERTAIN
                            )
                            reason_note = (
                                f" ({', '.join(verdict.reasons)})" if verdict.reasons else ""
                            )
                            log.info(
                                "[ok] [audio] %s — %s%s",
                                src.rel_path.as_posix(),
                                status.value,
                                reason_note,
                            )
                            audio_results.append(
                                FileResult(
                                    src,
                                    status,
                                    probes[src.path],
                                    verdict,
                                    None,
                                    None,
                                    None,
                                    None,
                                    None,
                                    None,
                                    None,
                                    0.0,
                                )
                            )
                    if audio_tasks:
                        total_aud = len(audio_tasks)
                        log.info(
                            "[stage] Audio: encoding %d music file(s) (effort=%s, jobs=%d)",
                            total_aud,
                            settings.effort,
                            settings.jobs,
                        )
                        if settings.jobs <= 1 or len(audio_tasks) == 1:
                            for idx, (src, pr, verdict) in enumerate(audio_tasks, start=1):
                                log.info(
                                    "[running] [audio %d/%d] %s (%s)",
                                    idx,
                                    total_aud,
                                    src.rel_path.as_posix(),
                                    _fmt_bytes(src.size_bytes),
                                )
                                ares = _audio_task(src, pr, verdict, settings, work_dir)
                                manifest.upsert_audio(ares, settings)
                                _log_audio_result(ares, idx, total_aud)
                                audio_results.append(ares)
                        else:
                            with ProcessPoolExecutor(
                                max_workers=settings.jobs,
                                mp_context=multiprocessing.get_context("spawn"),
                                initializer=_init_worker,
                            ) as pool:
                                pending_aud: set[Future[FileResult]] = set()
                                aud_iter = iter(enumerate(audio_tasks, start=1))
                                done_aud = 0
                                while True:
                                    while len(pending_aud) < settings.jobs:
                                        nxt_aud = next(aud_iter, None)
                                        if nxt_aud is None:
                                            break
                                        idx, (src, pr, verdict) = nxt_aud
                                        log.info(
                                            "[running] [audio %d/%d] %s (%s)",
                                            idx,
                                            total_aud,
                                            src.rel_path.as_posix(),
                                            _fmt_bytes(src.size_bytes),
                                        )
                                        pending_aud.add(
                                            pool.submit(
                                                _audio_task, src, pr, verdict, settings, work_dir
                                            )
                                        )
                                    if not pending_aud:
                                        break
                                    completed_aud, pending_aud = wait(
                                        pending_aud, return_when=FIRST_COMPLETED
                                    )
                                    for audio_future in completed_aud:
                                        done_aud += 1
                                        ares = audio_future.result()
                                        manifest.upsert_audio(ares, settings)
                                        _log_audio_result(ares, done_aud, total_aud)
                                        audio_results.append(ares)
        # Stage B4: videos (convertpsp H.264/AAC MP4 pipeline).
        if videos and settings.media in ("video", "auto"):
            video_tasks: list[tuple[Path, SourceFile]] = []
            for src in sorted(videos, key=lambda s: s.path):
                cached_vid = None if settings.force else manifest.video_up_to_date(src, settings)
                if cached_vid is not None:
                    out, size = cached_vid
                    log.info(
                        "[ok] [video] %s — skipped_up_to_date (%s)",
                        src.rel_path.as_posix(),
                        _fmt_bytes(size),
                    )
                    video_results.append(
                        VideoFileResult(
                            src,
                            Status.SKIPPED_UP_TO_DATE,
                            settings.video_resolution,
                            1,
                            out,
                            size,
                            None,
                            0.0,
                        )
                    )
                else:
                    video_tasks.append((_output_for(src, out_root), src))
            log.info(
                "[stage] Videos: %d to process, %d up-to-date (preset=%s, effort=%s, jobs=%d)",
                len(video_tasks),
                len(video_results),
                settings.video_resolution,
                settings.effort,
                settings.jobs,
            )
            if video_tasks:
                total_vid = len(video_tasks)
                if settings.jobs <= 1 or total_vid <= 1:
                    for idx, (out_path, src) in enumerate(video_tasks, start=1):
                        log.info(
                            "[running] [video %d/%d] %s (%s)",
                            idx,
                            total_vid,
                            src.rel_path.as_posix(),
                            _fmt_bytes(src.size_bytes),
                        )
                        vres = _video_task(src, out_path, settings, work_dir)
                        manifest.upsert_video(vres, settings)
                        _log_video_result(vres, idx, total_vid)
                        video_results.append(vres)
                else:
                    with ProcessPoolExecutor(
                        max_workers=settings.jobs,
                        mp_context=multiprocessing.get_context("spawn"),
                        initializer=_init_worker,
                    ) as pool:
                        pending_vid: set[Future[VideoFileResult]] = set()
                        vid_iter = iter(enumerate(video_tasks, start=1))
                        done_vid = 0
                        while True:
                            while len(pending_vid) < settings.jobs:
                                nxt_vid = next(vid_iter, None)
                                if nxt_vid is None:
                                    break
                                idx, (out_path, src) = nxt_vid
                                log.info(
                                    "[running] [video %d/%d] %s (%s)",
                                    idx,
                                    total_vid,
                                    src.rel_path.as_posix(),
                                    _fmt_bytes(src.size_bytes),
                                )
                                pending_vid.add(
                                    pool.submit(_video_task, src, out_path, settings, work_dir)
                                )
                            if not pending_vid:
                                break
                            completed_vid, pending_vid = wait(
                                pending_vid, return_when=FIRST_COMPLETED
                            )
                            for vid_future in completed_vid:
                                done_vid += 1
                                vres = vid_future.result()
                                manifest.upsert_video(vres, settings)
                                _log_video_result(vres, done_vid, total_vid)
                                video_results.append(vres)
    finally:
        manifest.close()
    results.sort(key=lambda r: r.source.path)
    pdf_results.sort(key=lambda r: r.source.path)
    audio_results.sort(key=lambda r: r.source.path)
    video_results.sort(key=lambda r: r.source.path)
    return RunSummary(
        images=tuple(results),
        audio=tuple(audio_results),
        pdfs=tuple(pdf_results),
        videos=tuple(video_results),
        ignored_by_extension=stats.ignored_by_extension,
    )
