"""Image candidate search against the 1 MB budget (spec §22.4, D-015).

`optimize` takes the scorer as an injected callable so it can be unit-tested with a fake,
exactly like the audio optimiser's `evaluate` (spec §8.7). All real I/O is Pillow-only:
no subprocess and no external image tool (invariant 11).
"""

import io
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from PIL import Image

from audioconvert.config import Settings
from audioconvert.image.quality import (
    MAX_TILE_PX,
    TILE_PX,
    passes,
    pixels,
    psnr_db,
    ssim_tiles,
)
from audioconvert.models import (
    REFERENCE_IMAGE_PARAMS,
    ImageCandidateEval,
    ImageOptimizeResult,
    ImageParams,
    ImageProbeInfo,
)

log = logging.getLogger(__name__)

MAX_EFFORT_IMAGE_TARGET_BYTES = 300_000
IMAGE_SCALES: tuple[float, ...] = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.25, 0.2, 0.15)
FAST_SCALES: tuple[float, ...] = (1.0, 0.8)
SUBSAMPLING: tuple[Literal[0, 1, 2], ...] = (0, 1, 2)  # 4:4:4 -> 4:2:2 -> 4:2:0


@dataclass(frozen=True, slots=True)
class ImageEffort:
    quality_step: int
    scales: tuple[float, ...]
    extra_tile: bool


def image_effort(settings: Settings) -> ImageEffort:
    """D-015: fast 20/step and two scales, normal the full grid, max adds the 16 px tile."""
    step = settings.image_quality_step
    if settings.effort == "fast":
        return ImageEffort(step * 2, FAST_SCALES, False)
    if settings.effort == "max":
        return ImageEffort(max(1, step // 2), IMAGE_SCALES, True)
    return ImageEffort(step, IMAGE_SCALES, False)


def output_format(settings: Settings, probe: ImageProbeInfo) -> Literal["jpeg", "png", "webp"]:
    """Never drop transparency: an alpha/palette source overrides `--image-format jpeg`."""
    if probe.has_alpha or probe.mode == "P":
        if settings.image_format == "jpeg":
            log.warning("image %s has alpha/palette: keeping PNG instead of JPEG", probe.mode)
            return "png"
        return settings.image_format
    return settings.image_format


def encode_image(img: Image.Image, params: ImageParams, icc: bytes | None) -> tuple[bytes, bool]:
    """Encode with Pillow. Returns (bytes, optimize_fallback).

    F18: JPEG `optimize=True` can raise `OSError: broken data stream` on high-entropy images;
    retry once with `optimize=False` and report it (D-015).
    """
    fmt = params.format.upper()
    kwargs: dict[str, Any] = {"format": fmt, "optimize": params.optimize}
    if fmt != "PNG":
        kwargs["quality"] = params.quality
    if fmt == "JPEG":
        kwargs["subsampling"] = params.subsampling
    if icc:
        kwargs["icc_profile"] = icc  # PNG, JPEG and WEBP all accept icc_profile
    buf = io.BytesIO()
    try:
        img.save(buf, **kwargs)
        return buf.getvalue(), False
    except OSError:
        if not params.optimize:
            raise
        retry = dict(kwargs, optimize=False)
        buf = io.BytesIO()
        img.save(buf, **retry)
        return buf.getvalue(), True


def decode_image(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img.load()
    return img


def reference_pixels(img: Image.Image, fmt: Literal["jpeg", "png", "webp"]) -> object:
    """Decoded q95/sub0/optimize=False reference at the candidate's dimensions (D-015)."""
    params = ImageParams(
        fmt, img.width, img.height, REFERENCE_IMAGE_PARAMS.quality, 0, False, False
    )
    data, _ = encode_image(img, params, _icc_of(img))
    return decode_image(data)


def _icc_of(img: Image.Image) -> bytes | None:
    value = img.info.get("icc_profile")
    return value if isinstance(value, bytes) else None


def base_dimensions(settings: Settings, probe: ImageProbeInfo) -> tuple[int, int]:
    """Explicit width/height, with aspect ratio preserved when only one is given."""
    w, h = settings.image_width, settings.image_height
    if w is None and h is None:
        return probe.width, probe.height
    if w is not None and h is not None:
        return w, h
    if w is not None:
        return w, max(1, round(w * probe.height / probe.width))
    assert h is not None
    return max(1, round(h * probe.width / probe.height)), h


Scorer = Callable[[ImageParams, Image.Image, object, Settings, bytes | None], ImageCandidateEval]


def score(
    params: ImageParams,
    img: Image.Image,
    ref_px: object,
    settings: Settings,
    icc: bytes | None,
) -> ImageCandidateEval:
    """Encode one candidate, measure it and apply the D-015 guards."""
    data, fallback = encode_image(img, params, icc)
    deg = decode_image(data)
    ref = pixels(ref_px)
    deg_px = pixels(deg)
    ssim, ssim_p10, ssim_min = ssim_tiles(ref, deg_px, TILE_PX)
    psnr = psnr_db(ref, deg_px)
    if settings.effort == "max":
        ssim16, _, _ = ssim_tiles(ref, deg_px, MAX_TILE_PX)
        ssim = min(ssim, ssim16)
    ok, reasons = passes(
        ssim,
        ssim_p10,
        psnr,
        ssim_floor=settings.image_ssim_floor,
        ssim_p10_floor=settings.image_ssim_p10_floor,
        psnr_min_db=settings.image_psnr_min_db,
    )
    if len(data) > settings.image_target_bytes:
        reasons = (*reasons, "budget")
        ok = False
    if params.keep_alpha and "A" not in deg.getbands() and "transparency" not in deg.info:
        reasons = (*reasons, "alpha_lost")
        ok = False
    return ImageCandidateEval(
        params=params,
        bytes=len(data),
        ssim=ssim,
        ssim_p10=ssim_p10,
        ssim_min=ssim_min,
        psnr_db=psnr,
        passed=ok,
        fail_reasons=reasons,
        optimize_fallback=fallback,
    )


def _search_budget(
    img: Image.Image,
    probe: ImageProbeInfo,
    settings: Settings,
    fmt: Literal["jpeg", "png", "webp"],
    base_w: int,
    base_h: int,
    icc: bytes | None,
    effort: ImageEffort,
    scorer: Scorer,
    evaluations: list[ImageCandidateEval],
) -> tuple[tuple[ImageParams, ImageCandidateEval] | None, bool]:
    grid = list(
        range(REFERENCE_IMAGE_PARAMS.quality, settings.image_quality_min - 1, -effort.quality_step)
    )
    stopped_by_min_side = False
    for scale in effort.scales:
        w = max(1, round(base_w * scale))
        h = max(1, round(base_h * scale))
        if max(w, h) < settings.image_min_side:
            stopped_by_min_side = True
            break
        if (w, h) != (probe.width, probe.height):
            scaled = img.resize((w, h), Image.Resampling.LANCZOS)
        else:
            scaled = img
        ref_px = reference_pixels(scaled, fmt)
        scale_best: tuple[ImageParams, ImageCandidateEval] | None = None
        for q in grid:
            for sub in SUBSAMPLING:
                params = ImageParams(fmt, w, h, q, sub, True, False, scale)
                ev = scorer(params, scaled, ref_px, settings, icc)
                evaluations.append(ev)
                if ev.passed:
                    scale_best = (params, ev)
                    break  # a larger-subsampling encode at this q is smaller, not closer to the cap
            if scale_best is not None:
                break  # lower q only produces smaller files
        if scale_best is not None:
            return scale_best, False  # first scale with a passing candidate needs least shrinking
    return None, stopped_by_min_side


def optimize(
    img: Image.Image,
    probe: ImageProbeInfo,
    settings: Settings,
    source_size: int,
    *,
    scorer: Scorer = score,
) -> ImageOptimizeResult:
    """Search dimensions and quality for the largest passing image under the budget.

    In `max` effort, first targets 300 KB (with a lower min-side/quality floor) and falls back
    to the standard 1 MB budget if 300 KB cannot be met without dropping below quality guards.
    """
    from dataclasses import replace

    effort = image_effort(settings)
    fmt = output_format(settings, probe)
    base_w, base_h = base_dimensions(settings, probe)
    icc = _icc_of(img)

    base = (
        img.resize((base_w, base_h), Image.Resampling.LANCZOS)
        if (base_w, base_h) != (probe.width, probe.height)
        else img
    )
    ref_params = ImageParams(fmt, base_w, base_h, REFERENCE_IMAGE_PARAMS.quality, 0, False, False)
    reference = scorer(ref_params, base, base, settings, icc)
    evaluations = [reference]

    # Alpha/palette sources have no lossy lever: a lossless Pillow re-write is the only candidate.
    if probe.has_alpha or probe.mode == "P":
        params = ImageParams(fmt, base_w, base_h, 90, 0, True, True)
        candidate = scorer(params, base, reference_pixels(base, fmt), settings, icc)
        evaluations.append(candidate)
        chosen = params if candidate.passed and candidate.bytes < source_size else None
        return ImageOptimizeResult(
            chosen=chosen,
            reference=reference,
            evaluations=tuple(evaluations),
            fallback="none" if chosen else "passthrough_not_smaller",
            target_bytes=settings.image_target_bytes,
        )

    if settings.effort == "max" and settings.image_target_bytes > MAX_EFFORT_IMAGE_TARGET_BYTES:
        max_settings = replace(
            settings,
            image_target_bytes=MAX_EFFORT_IMAGE_TARGET_BYTES,
            image_min_side=min(settings.image_min_side, 640),
            image_quality_min=min(settings.image_quality_min, 35),
        )
        best_max, _ = _search_budget(
            img, probe, max_settings, fmt, base_w, base_h, icc, effort, scorer, evaluations
        )
        if best_max is not None:
            return ImageOptimizeResult(
                chosen=best_max[0],
                reference=reference,
                evaluations=tuple(evaluations),
                fallback="none",
                target_bytes=MAX_EFFORT_IMAGE_TARGET_BYTES,
            )

    best, stopped_by_min_side = _search_budget(
        img, probe, settings, fmt, base_w, base_h, icc, effort, scorer, evaluations
    )
    if best is not None:
        return ImageOptimizeResult(
            chosen=best[0],
            reference=reference,
            evaluations=tuple(evaluations),
            fallback="none",
            target_bytes=settings.image_target_bytes,
        )
    fallback: Literal["quality_floor", "min_side", "budget_unmet"] = "quality_floor"
    if stopped_by_min_side:
        fallback = "min_side"
    elif any("budget" in ev.fail_reasons for ev in evaluations):
        fallback = "budget_unmet"
    return ImageOptimizeResult(
        chosen=None,
        reference=reference,
        evaluations=tuple(evaluations),
        fallback=fallback,
        target_bytes=settings.image_target_bytes,
    )
