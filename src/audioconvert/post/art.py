"""Cover art extraction and shrinking (spec §10.2, §10.3)."""

import io
from pathlib import Path

from mutagen import File
from PIL import Image, ImageOps


def extract_art(path: Path) -> bytes | None:
    """Return raw image bytes from the source, preferring a front cover."""
    try:
        audio = File(path)
    except Exception:
        return None
    if audio is None or audio.tags is None:
        return None
    tags = audio.tags
    pictures = []
    for key in tags:
        if key.startswith("APIC"):
            pictures.append((str(key), tags[key].data))
        elif key == "covr":
            for item in tags[key]:
                pictures.append(("covr", bytes(item)))
        elif key == "metadata_block_picture":
            import base64

            for item in tags[key]:
                import contextlib

                with contextlib.suppress(Exception):
                    pictures.append(("picture", base64.b64decode(item)))
    if hasattr(audio, "pictures"):
        for pic in audio.pictures:
            if pic.type == 3:
                return bytes(pic.data)
            pictures.append((str(pic.type), bytes(pic.data)))
    for _, data in pictures:
        if data[:2] == b"\xff\xd8" or data[:8] == b"\x89PNG\r\n\x1a\n":
            return data
    return None


def shrink_art(data: bytes, *, max_px: int, max_bytes: int) -> bytes | None:
    """Baseline JPEG, longest side <= max_px, progressively lower quality to fit max_bytes."""
    try:
        opened = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(opened).convert("RGB")
        img.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
        for quality in (75, 60, 45):
            buf = io.BytesIO()
            img.save(
                buf,
                format="JPEG",
                quality=quality,
                optimize=True,
                progressive=False,
                icc_profile=None,
            )
            if buf.tell() <= max_bytes:
                if data[:2] == b"\xff\xd8" and len(data) < buf.tell():
                    return data
                return buf.getvalue()
        return None
    except Exception:
        return None
