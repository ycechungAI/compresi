"""One PDF end to end. Runs in a worker; never touches the source (invariant 1)."""

import hashlib
import json
import logging
import os
import shutil
import time
import uuid
from pathlib import Path

from audioconvert import proc
from audioconvert.config import Settings
from audioconvert.errors import MissingToolError, ProbeError, ToolError
from audioconvert.models import PdfFileResult, SourceFile, Status

log = logging.getLogger(__name__)

_EFFORT_PDF: dict[str, tuple[float, int, int]] = {
    "fast": (0.75, 200, 2400),
    "normal": (0.55, 150, 1800),
    "max": (0.35, 110, 1400),
}
_COMPILE_TIMEOUT_S = 60.0
_COMPRESS_TIMEOUT_S = 300.0
_SWIFT_SOURCE = Path(__file__).with_name("pdf_compress.swift")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pdf_profile(settings: Settings) -> tuple[float, int, int]:
    """Return (quality, max_dpi, max_px) for the active effort and overrides."""
    def_q, def_dpi, def_px = _EFFORT_PDF.get(settings.effort, _EFFORT_PDF["normal"])
    quality = settings.pdf_quality if settings.pdf_quality is not None else def_q
    max_dpi = settings.pdf_max_dpi if settings.pdf_max_dpi is not None else def_dpi
    max_px = settings.pdf_max_px if settings.pdf_max_px is not None else def_px
    return quality, max_dpi, max_px


def ensure_pdf_helper(work_dir: Path) -> Path:
    """Compile the native PDFKit/Quartz helper once into `work_dir`."""
    work_dir.mkdir(parents=True, exist_ok=True)
    binary = work_dir / "pdf_compress"
    if binary.exists() and binary.stat().st_mtime_ns >= _SWIFT_SOURCE.stat().st_mtime_ns:
        return binary
    swiftc = shutil.which("swiftc")
    if swiftc is None:
        raise MissingToolError("swiftc not found (install Xcode Command Line Tools for PDFs)")
    tmp_bin = work_dir / f"pdf_compress.{uuid.uuid4().hex}"
    try:
        proc.run(
            [
                swiftc,
                "-O",
                str(_SWIFT_SOURCE),
                "-framework",
                "PDFKit",
                "-framework",
                "Quartz",
                "-o",
                str(tmp_bin),
            ],
            timeout_s=_COMPILE_TIMEOUT_S,
        )
        os.replace(tmp_bin, binary)
    finally:
        tmp_bin.unlink(missing_ok=True)
    return binary


def compress_pdf(
    source_path: Path,
    tmp_out: Path,
    *,
    quality: float,
    max_dpi: int,
    max_px: int,
    helper_bin: Path,
) -> tuple[int, str, int]:
    """Run the native PDF compressor, returning (pages, strategy, out_bytes)."""
    argv = [
        str(helper_bin),
        str(source_path),
        str(tmp_out),
        f"{quality:.2f}",
        str(max_dpi),
        str(max_px),
    ]
    result = proc.run(argv, timeout_s=_COMPRESS_TIMEOUT_S, check=False)
    if result.returncode == 2:
        raise ProbeError("not_pdf")
    if result.returncode == 3:
        raise ProbeError("encrypted")
    if result.returncode != 0:
        err = result.stderr.decode("utf-8", errors="replace").strip()
        msg = err or f"pdf_compress failed (exit {result.returncode})"
        raise ToolError(argv, result.returncode, msg)
    data = json.loads(result.stdout.decode("utf-8"))
    return int(data["pages"]), str(data["strategy"]), int(data["out_bytes"])


def process_pdf(
    source: SourceFile,
    out_path: Path,
    settings: Settings,
    work_dir: Path,
    helper_bin: Path | None = None,
) -> PdfFileResult:
    """Compress, validate and atomically write one PDF."""
    started = time.perf_counter()
    work_dir.mkdir(parents=True, exist_ok=True)
    digest_before = _sha256(source.path)
    final = (
        out_path.with_name(f"{out_path.stem}_compressed.pdf")
        if out_path == source.path and not settings.overwrite
        else out_path
    )
    tmp = work_dir / f"{uuid.uuid4().hex}.pdf"
    try:
        binary = helper_bin if helper_bin is not None else ensure_pdf_helper(work_dir)
        quality, max_dpi, max_px = pdf_profile(settings)
        pages, strategy, out_bytes = compress_pdf(
            source.path,
            tmp,
            quality=quality,
            max_dpi=max_dpi,
            max_px=max_px,
            helper_bin=binary,
        )
        if out_bytes >= source.size_bytes:
            tmp.unlink(missing_ok=True)
            shutil.copyfile(source.path, tmp)
            status = Status.PDF_PASSTHROUGH
            strategy = "passthrough"
        else:
            status = Status.PDF_COMPRESSED
        final.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp, final)
        if _sha256(source.path) != digest_before:
            raise RuntimeError("source changed during PDF processing (invariant 1)")
        return PdfFileResult(
            source,
            status,
            pages,
            strategy,
            final,
            final.stat().st_size,
            None,
            time.perf_counter() - started,
        )
    except ProbeError as exc:
        tmp.unlink(missing_ok=True)
        reason = str(exc)
        status = Status.SKIPPED_ENCRYPTED_PDF if reason == "encrypted" else Status.SKIPPED_NOT_PDF
        return PdfFileResult(
            source,
            status,
            None,
            None,
            None,
            None,
            reason,
            time.perf_counter() - started,
        )
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        log.debug("PDF worker failed for %s", source.path, exc_info=True)
        return PdfFileResult(
            source,
            Status.ERROR,
            None,
            None,
            None,
            None,
            f"{type(exc).__name__}: {exc}"[:300],
            time.perf_counter() - started,
        )
