"""Image output validation (spec §22.6, V-I1–V-I6). Pillow only, no subprocess."""

from pathlib import Path

from PIL import Image, JpegImagePlugin, UnidentifiedImageError

from audioconvert.models import ImageParams, ImageProbeInfo, ImageValidationReport


def validate_image(
    path: Path,
    params: ImageParams,
    source: ImageProbeInfo,
    *,
    target_bytes: int,
) -> ImageValidationReport:
    """Check a candidate before it is allowed to replace the source."""
    problems: list[str] = []
    size = path.stat().st_size
    try:
        with Image.open(path) as check:
            check.verify()
        with Image.open(path) as img:
            img.load()
            fmt = img.format or ""
            mode = img.mode
            width, height = img.size
            bands = img.getbands()
            has_alpha = ("A" in bands) or ("transparency" in img.info)
            has_icc = bool(img.info.get("icc_profile"))
            if fmt != params.format.upper():
                problems.append(f"format:{fmt}")
            if (params.width is not None and width != params.width) or (
                params.height is not None and height != params.height
            ):
                problems.append(f"dimensions:{width}x{height}")
            if has_alpha != source.has_alpha:
                problems.append(f"alpha:{has_alpha}")
            if has_icc != source.has_icc:
                problems.append(f"icc:{has_icc}")
            if fmt == "JPEG":
                if mode not in ("RGB", "L"):
                    problems.append(f"jpeg_mode:{mode}")
                if img.info.get("progressive", False):
                    problems.append("progressive_jpeg")
                sampling = JpegImagePlugin.get_sampling(img)
                if sampling not in (0, 1, 2):
                    problems.append(f"subsampling:{sampling}")
            if img.info.get("exif") or "xmp" in img.info:
                problems.append("junk_metadata")
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        problems.append(f"decode:{type(exc).__name__}")
        fmt, mode, width, height = "", "", 0, 0
    if size > target_bytes:
        problems.append(f"budget:{size}")
    return ImageValidationReport(
        ok=not problems,
        problems=tuple(problems),
        format=fmt,
        width=width,
        height=height,
        mode=mode,
    )
