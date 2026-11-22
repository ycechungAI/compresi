"""Pillow probe for image files (spec §22.2). No subprocess, no writes."""

from pathlib import Path

from PIL import Image, UnidentifiedImageError

from audioconvert.errors import ProbeError
from audioconvert.models import ImageProbeInfo


def probe_image(path: Path) -> ImageProbeInfo:
    """Describe an image without decoding its whole pixel data more than once.

    `verify()` checks structural integrity; the second open reads mode, size and metadata.
    Animated images are reported as `n_frames > 1` and skipped later in the pipeline —
    converting only the first frame would change the content (spec §22.2).
    """
    try:
        with Image.open(path) as check:
            check.verify()
        with Image.open(path) as img:
            img.load()
            fmt = img.format or ""
            if fmt == "MPO":
                # Camera multi-picture files carry a second frame (often a thumbnail or depth
                # map). The first frame is the photograph: treat it as a still JPEG (F20).
                fmt = "JPEG"
            return ImageProbeInfo(
                format=fmt,
                mode=img.mode,
                width=img.width,
                height=img.height,
                n_frames=int(getattr(img, "n_frames", 1)),
                has_alpha=("A" in img.getbands()) or ("transparency" in img.info),
                has_icc=bool(img.info.get("icc_profile")),
                has_exif=bool(img.info.get("exif")),
            )
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise ProbeError("not_image", str(exc)) from exc
