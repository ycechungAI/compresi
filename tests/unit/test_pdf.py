"""PDF discovery, pipeline, manifest caching, and runner routing tests."""

from pathlib import Path

import pytest
from rich.console import Console

from audioconvert import report, runner
from audioconvert.config import Settings, settings_hash
from audioconvert.discovery import DiscoveryStats, discover
from audioconvert.errors import ProbeError
from audioconvert.models import PdfFileResult, SourceFile, Status
from audioconvert.pdf import pipeline as pdf_pipeline

pytestmark = pytest.mark.unit


def _tree(tmp_path: Path) -> Path:
    folder = tmp_path / "library"
    folder.mkdir()
    (folder / "doc.pdf").write_bytes(b"%PDF-1.4\n" + b"x" * 200)
    (folder / "photo.jpg").write_bytes(b"img" * 10)
    (folder / "song.flac").write_bytes(b"aud" * 10)
    (folder / "notes.txt").write_bytes(b"txt" * 10)
    nested = folder / "sub"
    nested.mkdir()
    (nested / "scan.PDF").write_bytes(b"%PDF-1.4\n" + b"y" * 200)
    return folder


def _names(folder: Path, media: str, recursive: bool = False) -> set[str]:
    found = list(
        discover(
            folder,
            recursive=recursive,
            follow_symlinks=False,
            probe_all=False,
            stats=DiscoveryStats(),
            media=media,
        )
    )
    return {f.rel_path.as_posix() for f in found}


def test_pdf_mode_only_yields_pdfs(tmp_path: Path) -> None:
    assert _names(_tree(tmp_path), "pdf", recursive=True) == {"doc.pdf", "sub/scan.PDF"}


def test_auto_mode_yields_images_pdfs_and_audio(tmp_path: Path) -> None:
    assert _names(_tree(tmp_path), "auto", recursive=True) == {
        "doc.pdf",
        "sub/scan.PDF",
        "photo.jpg",
        "song.flac",
    }


def test_pdf_settings_affect_hash() -> None:
    base = Settings(media="pdf")
    assert settings_hash(base) != settings_hash(Settings(media="pdf", pdf_quality=0.4))
    assert settings_hash(base) != settings_hash(Settings(media="pdf", pdf_max_dpi=120))


def test_pdf_profile_respects_effort_and_overrides() -> None:
    assert pdf_pipeline.pdf_profile(Settings(effort="fast")) == (0.75, 200, 2400)
    assert pdf_pipeline.pdf_profile(Settings(effort="normal")) == (0.55, 150, 1800)
    assert pdf_pipeline.pdf_profile(Settings(effort="max")) == (0.35, 110, 1400)
    assert pdf_pipeline.pdf_profile(
        Settings(effort="normal", pdf_quality=0.42, pdf_max_dpi=96, pdf_max_px=1200)
    ) == (0.42, 96, 1200)


def test_process_pdf_compresses_and_preserves_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src_path = tmp_path / "in.pdf"
    src_bytes = b"%PDF-1.4\n" + b"a" * 500
    src_path.write_bytes(src_bytes)
    stat = src_path.stat()
    source = SourceFile(src_path, Path("in.pdf"), stat.st_size, stat.st_mtime_ns)
    out_path = tmp_path / "out" / "in.pdf"
    work_dir = tmp_path / "out" / ".audioconvert" / "tmp"

    def fake_compress(
        source_path: Path,
        tmp_out: Path,
        *,
        quality: float,
        max_dpi: int,
        max_px: int,
        helper_bin: Path,
    ) -> tuple[int, str, int]:
        tmp_out.write_bytes(b"%PDF-1.4\nsmall")
        return 3, "quartz_jpeg", tmp_out.stat().st_size

    monkeypatch.setattr(pdf_pipeline, "compress_pdf", fake_compress)
    res = pdf_pipeline.process_pdf(
        source, out_path, Settings(media="pdf"), work_dir, helper_bin=tmp_path / "bin"
    )
    assert res.status is Status.PDF_COMPRESSED
    assert res.pages == 3
    assert res.strategy == "quartz_jpeg"
    assert res.out_path == out_path
    assert res.out_bytes == len(b"%PDF-1.4\nsmall")
    assert src_path.read_bytes() == src_bytes


def test_process_pdf_passthrough_when_not_smaller(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src_path = tmp_path / "small.pdf"
    src_bytes = b"%PDF-1.4\ntiny"
    src_path.write_bytes(src_bytes)
    stat = src_path.stat()
    source = SourceFile(src_path, Path("small.pdf"), stat.st_size, stat.st_mtime_ns)
    out_path = tmp_path / "out" / "small.pdf"
    work_dir = tmp_path / "out" / ".audioconvert" / "tmp"

    def fake_compress(
        source_path: Path,
        tmp_out: Path,
        *,
        quality: float,
        max_dpi: int,
        max_px: int,
        helper_bin: Path,
    ) -> tuple[int, str, int]:
        tmp_out.write_bytes(b"%PDF-1.4\n" + b"z" * 100)
        return 1, "pdfkit_resave", tmp_out.stat().st_size

    monkeypatch.setattr(pdf_pipeline, "compress_pdf", fake_compress)
    res = pdf_pipeline.process_pdf(
        source, out_path, Settings(media="pdf"), work_dir, helper_bin=tmp_path / "bin"
    )
    assert res.status is Status.PDF_PASSTHROUGH
    assert res.strategy == "passthrough"
    assert out_path.read_bytes() == src_bytes


def test_process_pdf_single_file_never_overwrites_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src_path = tmp_path / "doc.pdf"
    src_bytes = b"%PDF-1.4\n" + b"a" * 300
    src_path.write_bytes(src_bytes)
    stat = src_path.stat()
    source = SourceFile(src_path, Path("doc.pdf"), stat.st_size, stat.st_mtime_ns)

    def fake_compress(
        source_path: Path,
        tmp_out: Path,
        *,
        quality: float,
        max_dpi: int,
        max_px: int,
        helper_bin: Path,
    ) -> tuple[int, str, int]:
        tmp_out.write_bytes(b"%PDF-1.4\nsmall")
        return 1, "quartz_jpeg", tmp_out.stat().st_size

    monkeypatch.setattr(pdf_pipeline, "compress_pdf", fake_compress)
    res = pdf_pipeline.process_pdf(
        source,
        src_path,
        Settings(media="pdf"),
        tmp_path / ".audioconvert" / "tmp",
        helper_bin=tmp_path / "bin",
    )
    assert res.status is Status.PDF_COMPRESSED
    assert res.out_path == tmp_path / "doc_compressed.pdf"
    assert src_path.read_bytes() == src_bytes


def test_process_pdf_skips_encrypted_and_invalid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src_path = tmp_path / "locked.pdf"
    src_path.write_bytes(b"not really pdf")
    stat = src_path.stat()
    source = SourceFile(src_path, Path("locked.pdf"), stat.st_size, stat.st_mtime_ns)
    work_dir = tmp_path / "out" / ".audioconvert" / "tmp"

    def raise_encrypted(*args: object, **kwargs: object) -> tuple[int, str, int]:
        raise ProbeError("encrypted")

    monkeypatch.setattr(pdf_pipeline, "compress_pdf", raise_encrypted)
    res_enc = pdf_pipeline.process_pdf(
        source,
        tmp_path / "out" / "locked.pdf",
        Settings(media="pdf"),
        work_dir,
        helper_bin=tmp_path / "bin",
    )
    assert res_enc.status is Status.SKIPPED_ENCRYPTED_PDF

    def raise_not_pdf(*args: object, **kwargs: object) -> tuple[int, str, int]:
        raise ProbeError("not_pdf")

    monkeypatch.setattr(pdf_pipeline, "compress_pdf", raise_not_pdf)
    res_bad = pdf_pipeline.process_pdf(
        source,
        tmp_path / "out" / "locked.pdf",
        Settings(media="pdf"),
        work_dir,
        helper_bin=tmp_path / "bin",
    )
    assert res_bad.status is Status.SKIPPED_NOT_PDF


def test_runner_pdf_mode_routes_and_caches_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _tree(tmp_path)
    out = tmp_path / "out"
    seen: list[Path] = []

    monkeypatch.setattr(runner, "ensure_pdf_helper", lambda work_dir: tmp_path / "fake_helper")

    def fake_process_pdf(
        source: SourceFile,
        out_path: Path,
        settings: Settings,
        work_dir: Path,
        helper_bin: Path | None = None,
    ) -> PdfFileResult:
        seen.append(source.path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"%PDF-1.4\nok")
        return PdfFileResult(
            source, Status.PDF_COMPRESSED, 2, "quartz_jpeg", out_path, 11, None, 0.1
        )

    monkeypatch.setattr(runner, "process_pdf", fake_process_pdf)
    summary = runner.run_convert(folder, out, Settings(media="pdf", recursive=True, jobs=1))
    assert {p.name for p in seen} == {"doc.pdf", "scan.PDF"}
    assert len(summary.pdfs) == 2
    assert summary.images == ()
    assert summary.audio == ()

    # Second run hits SQLite pdf_files cache
    seen.clear()
    again = runner.run_convert(folder, out, Settings(media="pdf", recursive=True, jobs=1))
    assert seen == []
    assert {r.status for r in again.pdfs} == {Status.SKIPPED_UP_TO_DATE}

    # Report renders and writes cleanly
    report.render_convert(summary, Console(record=True))
    rep_path = tmp_path / "report.json"
    report.write_report(summary, Settings(media="pdf"), folder, out, rep_path)
    assert '"media": "pdf"' in rep_path.read_text()
