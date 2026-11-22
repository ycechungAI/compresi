"""Batch orchestration (spec §5.1, §13). v0.2 runs the image pass first.

The audio pipeline (todo P2–P6) is not implemented yet, so `run_convert` refuses work that
would need it instead of pretending to convert. `--media images` is fully functional.
"""

import logging
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from audioconvert.config import Settings
from audioconvert.discovery import AUDIO_EXTS, IMAGE_EXTS, VIDEO_EXTS, DiscoveryStats, discover
from audioconvert.image.pipeline import process_image
from audioconvert.manifest import ImageManifest
from audioconvert.models import ImageFileResult, SourceFile, Status

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RunSummary:
    """Results of one run, with image rows before audio rows (spec §15)."""

    images: tuple[ImageFileResult, ...]
    ignored_by_extension: int


def _init_worker() -> None:
    """Workers import neither torch nor visqol; keep BLAS/numba single-threaded (§13)."""
    for name in ("OMP_NUM_THREADS", "NUMBA_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ[name] = "1"


def _image_task(
    source: SourceFile, out_path: Path, settings: Settings, work_dir: Path
) -> ImageFileResult:
    return process_image(source, out_path, settings, work_dir)


def _is_image(source: SourceFile) -> bool:
    return source.path.suffix.lower().lstrip(".") in IMAGE_EXTS


def _output_for(source: SourceFile, out_root: Path) -> Path:
    return out_root / source.rel_path


def run_convert(input_path: Path, output_path: Path, settings: Settings) -> RunSummary:
    """Discover, route and process. Images (stage B1) always finish before audio (B2)."""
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
    images = [f for f in files if _is_image(f)]
    audio = [
        f
        for f in files
        if not _is_image(f) and f.path.suffix.lower().lstrip(".") in AUDIO_EXTS | VIDEO_EXTS
    ]
    if audio and settings.media in ("audio", "auto"):
        raise NotImplementedError(
            "audio conversion is not implemented yet (todo T6.4); use --media images"
        )

    work_dir = out_root / ".audioconvert" / "tmp"
    work_dir.mkdir(parents=True, exist_ok=True)
    manifest = ImageManifest(out_root / ".audioconvert" / "manifest.sqlite")
    try:
        tasks: list[tuple[Path, SourceFile]] = []
        results: list[ImageFileResult] = []
        for src in sorted(images, key=lambda s: s.path):
            cached = None if settings.force else manifest.up_to_date(src, settings)
            if cached is not None:
                out, size = cached
                results.append(
                    ImageFileResult(
                        src, Status.SKIPPED_UP_TO_DATE, None, None, None, out, size, None, 0.0
                    )
                )
            else:
                tasks.append((_output_for(src, out_root), src))
        if settings.jobs <= 1 or len(tasks) <= 1:
            for out_path, src in tasks:
                results.append(_image_task(src, out_path, settings, work_dir))
        else:
            with ProcessPoolExecutor(
                max_workers=settings.jobs,
                mp_context=multiprocessing.get_context("spawn"),
                initializer=_init_worker,
            ) as pool:
                futures = {
                    pool.submit(_image_task, src, out_path, settings, work_dir): src
                    for out_path, src in tasks
                }
                for future in as_completed(futures):
                    results.append(future.result())
        for result in results:
            if result.status is not Status.SKIPPED_UP_TO_DATE:
                manifest.upsert(result, settings)
    finally:
        manifest.close()
    results.sort(key=lambda r: r.source.path)
    return RunSummary(images=tuple(results), ignored_by_extension=stats.ignored_by_extension)
