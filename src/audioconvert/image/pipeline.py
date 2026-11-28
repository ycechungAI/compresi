"""One image end to end (spec §22.5). Runs in a worker; never touches the source."""

import hashlib
import logging
import os
import shutil
import time
import uuid
from pathlib import Path

from PIL import Image

from audioconvert.config import Settings
from audioconvert.errors import ProbeError
from audioconvert.image.optimizer import encode_image, optimize
from audioconvert.image.probe import probe_image
from audioconvert.image.validate import validate_image
from audioconvert.models import (
    ImageFileResult,
    ImageOptimizeResult,
    ImageParams,
    ImageValidationReport,
    SourceFile,
    Status,
)

log = logging.getLogger(__name__)

_SUFFIX = {"jpeg": ".jpg", "png": ".png", "webp": ".webp"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _source_params(fmt: str, width: int, height: int) -> ImageParams:
    known = {"JPEG": "jpeg", "PNG": "png", "WEBP": "webp"}
    out_fmt = known.get(fmt, "jpeg")
    return ImageParams(out_fmt, width, height, 90, 0, False, False)  # type: ignore[arg-type]


def _render(image: Image.Image, params: ImageParams) -> Image.Image:
    """Apply the chosen dimensions before encoding (the optimiser scores resized candidates)."""
    if params.width is None or params.height is None:
        return image
    if (params.width, params.height) == image.size:
        return image
    return image.resize((params.width, params.height), Image.Resampling.LANCZOS)


def process_image(
    source: SourceFile,
    out_path: Path,
    settings: Settings,
    work_dir: Path,
) -> ImageFileResult:
    """Probe, optimise, validate and atomically write one image."""
    started = time.perf_counter()
    work_dir.mkdir(parents=True, exist_ok=True)
    digest_before = _sha256(source.path)
    try:
        info = probe_image(source.path)
        if info.n_frames > 1 and info.format in ("GIF", "TIFF"):
            return ImageFileResult(
                source,
                Status.SKIPPED_ANIMATED_IMAGE,
                info,
                None,
                None,
                None,
                None,
                "animated",
                time.perf_counter() - started,
            )
        with Image.open(source.path) as opened:
            opened.load()
            icc = opened.info.get("icc_profile")
            icc_bytes = icc if isinstance(icc, bytes) else None
            image = opened.copy()
        if not info.has_alpha and info.mode not in ("RGB", "L", "P"):
            image = image.convert("RGB")
        opt = optimize(image, info, settings, source.size_bytes)
        params = opt.chosen
        final = out_path.with_suffix(_SUFFIX[params.format]) if params else out_path
        tmp = work_dir / f"{uuid.uuid4().hex}{final.suffix or '.img'}"
        validation: ImageValidationReport | None
        if params is None:
            shutil.copyfile(source.path, tmp)
            validation = validate_image(
                tmp,
                _source_params(info.format, info.width, info.height),
                info,
                target_bytes=max(opt.target_bytes, source.size_bytes),
            )
            status = Status.IMAGE_PASSTHROUGH
        else:
            data, _ = encode_image(_render(image, params), params, icc_bytes)
            tmp.write_bytes(data)
            validation = validate_image(
                tmp,
                params,
                info,
                target_bytes=opt.target_bytes,
            )
            if not validation.ok:
                # spec §22.5: one validation retry at a safer quality.
                retry = ImageParams(
                    params.format,
                    params.width,
                    params.height,
                    max(settings.image_quality_min, params.quality - settings.image_quality_step),
                    0,
                    params.optimize,
                    params.keep_alpha,
                    params.scale,
                )
                retry_data, _ = encode_image(_render(image, retry), retry, icc_bytes)
                tmp.write_bytes(retry_data)
                validation = validate_image(
                    tmp,
                    retry,
                    info,
                    target_bytes=opt.target_bytes,
                )
                opt = ImageOptimizeResult(
                    chosen=retry if validation.ok else None,
                    reference=opt.reference,
                    evaluations=opt.evaluations,
                    fallback="validation_retry",
                    target_bytes=opt.target_bytes,
                )
            if not validation.ok:
                # Cannot compress further safely: keep original as passthrough instead of failing.
                final = out_path
                shutil.copyfile(source.path, tmp)
                validation = validate_image(
                    tmp,
                    _source_params(info.format, info.width, info.height),
                    info,
                    target_bytes=max(opt.target_bytes, source.size_bytes),
                )
                status = Status.IMAGE_PASSTHROUGH
            else:
                status = Status.IMAGE_OPTIMIZED if params.keep_alpha else Status.IMAGE_COMPRESSED
        final.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp, final)
        if _sha256(source.path) != digest_before:
            raise RuntimeError("source changed during image processing (invariant 1)")
        return ImageFileResult(
            source,
            status,
            info,
            opt,
            validation,
            final,
            final.stat().st_size,
            None,
            time.perf_counter() - started,
        )
    except ProbeError as exc:
        return ImageFileResult(
            source,
            Status.SKIPPED_NOT_IMAGE,
            None,
            None,
            None,
            None,
            None,
            str(exc),
            time.perf_counter() - started,
        )
    except Exception as exc:  # spec §17: this is the image analogue of process_file's catch-all
        log.debug("image worker failed for %s", source.path, exc_info=True)
        return ImageFileResult(
            source,
            Status.ERROR,
            None,
            None,
            None,
            None,
            None,
            f"{type(exc).__name__}: {exc}"[:300],
            time.perf_counter() - started,
        )
