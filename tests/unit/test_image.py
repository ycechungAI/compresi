"""Unit tests for the v0.2 image pipeline (spec §22, D-015). Pillow/numpy only, no CLI."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from audioconvert.config import Settings
from audioconvert.image.optimizer import image_effort, optimize, output_format
from audioconvert.image.pipeline import process_image
from audioconvert.image.probe import probe_image
from audioconvert.image.quality import passes, psnr_db, ssim_tiles
from audioconvert.image.validate import validate_image
from audioconvert.models import (
    ImageCandidateEval,
    ImageParams,
    ImageProbeInfo,
    SourceFile,
    Status,
)

pytestmark = pytest.mark.unit


def _image(width: int = 120, height: int = 80, alpha: bool = False) -> Image.Image:
    rng = np.random.default_rng(3)
    data = rng.integers(30, 220, (height, width, 3), dtype=np.uint8)
    if alpha:
        rgba = np.dstack([data, np.full((height, width), 255, dtype=np.uint8)])
        return Image.fromarray(rgba, "RGBA")
    return Image.fromarray(data, "RGB")


def _probe(width: int = 120, height: int = 80, alpha: bool = False) -> ImageProbeInfo:
    return ImageProbeInfo(
        format="JPEG" if not alpha else "PNG",
        mode="RGBA" if alpha else "RGB",
        width=width,
        height=height,
        n_frames=1,
        has_alpha=alpha,
        has_icc=False,
        has_exif=False,
    )


def _eval(
    params: ImageParams, *, ok: bool = True, reasons: tuple[str, ...] = ()
) -> ImageCandidateEval:
    nbytes = params.quality * 12_000
    if not reasons and nbytes > 1_000_000:
        reasons = ("budget",)  # the fake models the hard cap like the real scorer does
    return ImageCandidateEval(
        params=params,
        bytes=nbytes,
        ssim=0.99,
        ssim_p10=0.97,
        ssim_min=0.9,
        psnr_db=40.0,
        passed=ok and not reasons,
        fail_reasons=reasons,
    )


# --- metrics and guards (D-015) -------------------------------------------------------


def test_ssim_of_identical_images_is_one() -> None:
    pixels = np.asarray(_image(), dtype=np.float32)
    mean, p10, minimum = ssim_tiles(pixels, pixels)
    assert mean == pytest.approx(1.0, abs=1e-9)
    assert p10 == pytest.approx(1.0, abs=1e-9)
    assert minimum == pytest.approx(1.0, abs=1e-9)


def test_degraded_image_scores_lower() -> None:
    ref = np.asarray(_image(), dtype=np.float32)
    deg = ref + np.float32(25.0)
    assert ssim_tiles(ref, deg)[0] < 1.0
    assert psnr_db(ref, deg) < psnr_db(ref, ref)


def test_guards_use_mean_p10_and_psnr_not_min() -> None:
    settings = Settings()
    assert passes(
        0.99,
        0.97,
        40.0,
        ssim_floor=settings.image_ssim_floor,
        ssim_p10_floor=settings.image_ssim_p10_floor,
        psnr_min_db=settings.image_psnr_min_db,
    ) == (True, ())
    ok, reasons = passes(0.99, 0.90, 30.0, ssim_floor=0.98, ssim_p10_floor=0.95, psnr_min_db=35.0)
    assert not ok and "ssim_p10_floor" in reasons and "psnr_floor" in reasons


# --- effort and format policy ---------------------------------------------------------


def test_image_effort_matches_d015() -> None:
    assert image_effort(Settings(effort="fast")).quality_step == 20
    assert image_effort(Settings(effort="normal")).quality_step == 10
    assert image_effort(Settings(effort="max")).extra_tile is True


def test_alpha_source_keeps_a_transparent_format() -> None:
    fmt = output_format(Settings(image_format="jpeg"), _probe(alpha=True))
    assert fmt == "png"


def test_non_alpha_source_uses_configured_format() -> None:
    assert output_format(Settings(image_format="webp"), _probe()) == "webp"


# --- optimiser with an injected scorer ------------------------------------------------


def test_optimizer_picks_largest_passing_candidate_under_budget() -> None:
    result = optimize(
        _image(),
        _probe(),
        Settings(image_min_side=1),
        2_000_000,
        scorer=lambda p, i, r, s, icc: _eval(p),
    )
    assert result.chosen is not None
    assert result.chosen.quality == 75  # q85 is 1,020,000 B (over the cap); q75 fits
    assert result.evaluations[-1].bytes <= 1_000_000
    assert result.fallback == "none"
    assert any(e.params == result.chosen and e.passed for e in result.evaluations)


def test_optimizer_all_fail_is_passthrough() -> None:
    result = optimize(
        _image(),
        _probe(),
        Settings(image_min_side=1),
        2_000_000,
        scorer=lambda p, i, r, s, icc: _eval(p, ok=False, reasons=("ssim_floor",)),
    )
    assert result.chosen is None
    assert result.fallback == "quality_floor"


def test_optimizer_budget_failure_has_its_own_fallback() -> None:
    result = optimize(
        _image(),
        _probe(),
        Settings(image_min_side=1),
        2_000_000,
        scorer=lambda p, i, r, s, icc: _eval(p, ok=False, reasons=("budget",)),
    )
    assert result.chosen is None
    assert result.fallback == "budget_unmet"


def test_optimizer_respects_explicit_dimensions_and_aspect_ratio() -> None:
    settings = Settings(image_width=60, image_min_side=1)  # height derived from 80/120 -> 40
    seen: list[ImageParams] = []

    def scorer(
        p: ImageParams, i: object, r: object, s: Settings, icc: bytes | None
    ) -> ImageCandidateEval:
        seen.append(p)
        return _eval(p)

    optimize(_image(), _probe(), settings, 2_000_000, scorer=scorer)
    assert seen[0].width == 60 and seen[0].height == 40
    assert any(p.scale < 1.0 for p in seen) is False  # scale 1.0 already passes the fake budget


# --- probe, validation and end-to-end -------------------------------------------------


def test_probe_reports_an_animated_gif(tmp_path: Path) -> None:
    path = tmp_path / "anim.gif"
    frames = [Image.new("RGB", (20, 20), (i * 40, 90, 120)) for i in range(3)]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=100, loop=0)
    info = probe_image(path)
    assert info.n_frames == 3
    assert info.format == "GIF"


def test_validation_rejects_a_truncated_jpeg(tmp_path: Path) -> None:
    path = tmp_path / "bad.jpg"
    _image().save(path, format="JPEG", quality=85)
    data = path.read_bytes()
    path.write_bytes(data[: len(data) // 2])
    report = validate_image(
        path, ImageParams("jpeg", 120, 80, 85, 0, True, False), _probe(), target_bytes=1_000_000
    )
    assert not report.ok
    assert any(p.startswith("decode:") for p in report.problems)


def test_pipeline_writes_a_valid_image_and_leaves_source_untouched(tmp_path: Path) -> None:
    src_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    src_dir.mkdir()
    source_path = src_dir / "photo.jpg"
    _image(300, 200).save(source_path, format="JPEG", quality=95)
    before = source_path.read_bytes()
    src = SourceFile(
        source_path, Path("photo.jpg"), source_path.stat().st_size, source_path.stat().st_mtime_ns
    )
    result = process_image(
        src, out_dir / "photo.jpg", Settings(image_min_side=1), out_dir / ".audioconvert" / "tmp"
    )
    assert result.status is Status.IMAGE_COMPRESSED
    assert result.out_path is not None and result.out_path.exists()
    assert result.out_bytes is not None and result.out_bytes <= 1_000_000
    assert result.validation is not None and result.validation.ok
    assert source_path.read_bytes() == before


def test_pipeline_skips_animated_gif(tmp_path: Path) -> None:
    src_dir = tmp_path / "in"
    src_dir.mkdir()
    path = src_dir / "anim.gif"
    frames = [Image.new("RGB", (20, 20), (i * 40, 90, 120)) for i in range(3)]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=100, loop=0)
    src = SourceFile(path, Path("anim.gif"), path.stat().st_size, path.stat().st_mtime_ns)
    result = process_image(src, tmp_path / "out.gif", Settings(image_min_side=1), tmp_path / "tmp")
    assert result.status is Status.SKIPPED_ANIMATED_IMAGE
    assert result.out_path is None
