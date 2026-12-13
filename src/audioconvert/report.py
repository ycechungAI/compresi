"""Rich rendering and JSON reports (spec §5.2, §15). Formatting only, no checks."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from audioconvert.config import Settings
from audioconvert.models import ToolCheck
from audioconvert.runner import RunSummary


def _found_cell(check: ToolCheck) -> str:
    if not check.found:
        return "[red]no[/]" if check.required else "[dim]no[/]"
    return "[yellow]yes[/]" if check.warn else "[green]yes[/]"


def render_doctor(
    checks: Sequence[ToolCheck], missing: Sequence[ToolCheck], console: Console
) -> None:
    """Print the doctor table, then a summary line if any required row is missing."""
    table = Table(title="audioconvert doctor")
    table.add_column("Name", no_wrap=True)
    table.add_column("Required", no_wrap=True)
    table.add_column("Found", no_wrap=True)
    table.add_column("Version", no_wrap=True)
    table.add_column("Notes", overflow="fold")
    for check in checks:
        table.add_row(
            check.name,
            "required" if check.required else "optional",
            _found_cell(check),
            check.version or "-",
            escape(check.notes),
        )
    console.print(table)

    if missing:
        names = ", ".join(check.name for check in missing)
        console.print(
            f"[red]Required dependencies missing:[/] {escape(names)}. See the notes above."
        )


def render_convert(summary: RunSummary, console: Console) -> None:
    """Print the image, PDF, audio, and video results (spec §15)."""
    if summary.images or (not summary.pdfs and not summary.audio and not summary.videos):
        table = Table(title="audioconvert convert (images)")
        table.add_column("File", overflow="fold")
        table.add_column("Status")
        table.add_column("Bytes", justify="right")
        table.add_column("SSIM", justify="right")
        table.add_column("Fallback")
        for row in summary.images:
            opt = row.optimize
            table.add_row(
                escape(row.source.rel_path.as_posix()),
                row.status.value,
                str(row.out_bytes or "-"),
                f"{opt.reference.ssim:.4f}" if opt else "-",
                opt.fallback if opt else "-",
            )
        console.print(table)
    if summary.pdfs:
        ptable = Table(title="audioconvert convert (pdfs)")
        ptable.add_column("File", overflow="fold")
        ptable.add_column("Status")
        ptable.add_column("Pages", justify="right")
        ptable.add_column("Bytes", justify="right")
        ptable.add_column("Strategy")
        for pdf_row in summary.pdfs:
            ptable.add_row(
                escape(pdf_row.source.rel_path.as_posix()),
                pdf_row.status.value,
                str(pdf_row.pages or "-"),
                str(pdf_row.out_bytes or "-"),
                escape(pdf_row.strategy or pdf_row.error or "-"),
            )
        console.print(ptable)
    if summary.audio:
        atable = Table(title="audioconvert convert (audio)")
        atable.add_column("File", overflow="fold")
        atable.add_column("Status")
        atable.add_column("Bytes", justify="right")
        atable.add_column("Error")
        for audio_row in summary.audio:
            atable.add_row(
                escape(audio_row.source.rel_path.as_posix()),
                audio_row.status.value,
                str(audio_row.out_bytes or "-"),
                escape(audio_row.error or ""),
            )
        console.print(atable)
    if summary.videos:
        vtable = Table(title="audioconvert convert (videos)")
        vtable.add_column("File", overflow="fold")
        vtable.add_column("Status")
        vtable.add_column("Preset")
        vtable.add_column("Parts", justify="right")
        vtable.add_column("Bytes", justify="right")
        vtable.add_column("Error")
        for video_row in summary.videos:
            vtable.add_row(
                escape(video_row.source.rel_path.as_posix()),
                video_row.status.value,
                video_row.resolution,
                str(video_row.parts or "-"),
                str(video_row.out_bytes or "-"),
                escape(video_row.error or ""),
            )
        console.print(vtable)
    total_in = sum(r.source.size_bytes for r in summary.images)
    total_out = sum(r.out_bytes or 0 for r in summary.images)
    pdf_in = sum(r.source.size_bytes for r in summary.pdfs)
    pdf_out = sum(r.out_bytes or 0 for r in summary.pdfs)
    vid_in = sum(r.source.size_bytes for r in summary.videos)
    vid_out = sum(r.out_bytes or 0 for r in summary.videos)
    console.print(
        f"images: {len(summary.images)} · "
        f"in {total_in:,} B → out {total_out:,} B · "
        f"pdfs: {len(summary.pdfs)} ({pdf_in:,} B → {pdf_out:,} B) · "
        f"videos: {len(summary.videos)} ({vid_in:,} B → {vid_out:,} B) · "
        f"ignored by extension: {summary.ignored_by_extension}"
    )


def write_report(
    summary: RunSummary,
    settings: Settings,
    input_path: Path,
    output_path: Path,
    path: Path,
) -> None:
    """Write the §15 JSON report. Image rows come first (§5.1)."""
    files = []
    for r in summary.images:
        opt = r.optimize
        params = None
        if opt is not None and opt.chosen is not None:
            params = {
                "format": opt.chosen.format,
                "width": opt.chosen.width,
                "height": opt.chosen.height,
                "quality": opt.chosen.quality,
                "subsampling": opt.chosen.subsampling,
                "scale": opt.chosen.scale,
            }
        files.append(
            {
                "media": "image",
                "source": str(r.source.path),
                "status": r.status.value,
                "out": str(r.out_path) if r.out_path else None,
                "out_bytes": r.out_bytes,
                "params": params,
                "ssim": opt.reference.ssim if opt else None,
                "psnr_db": opt.reference.psnr_db if opt else None,
                "fallback": opt.fallback if opt else None,
                "validation_problems": list(r.validation.problems) if r.validation else [],
                "error": r.error,
                "elapsed_s": round(r.elapsed_s, 3),
            }
        )
    for pdf_row in summary.pdfs:
        files.append(
            {
                "media": "pdf",
                "source": str(pdf_row.source.path),
                "status": pdf_row.status.value,
                "pages": pdf_row.pages,
                "strategy": pdf_row.strategy,
                "out": str(pdf_row.out_path) if pdf_row.out_path else None,
                "out_bytes": pdf_row.out_bytes,
                "error": pdf_row.error,
                "elapsed_s": round(pdf_row.elapsed_s, 3),
            }
        )
    for audio_row in summary.audio:
        files.append(
            {
                "media": "audio",
                "source": str(audio_row.source.path),
                "status": audio_row.status.value,
                "decision": (
                    audio_row.classification.decision.value if audio_row.classification else None
                ),
                "out": str(audio_row.out_path) if audio_row.out_path else None,
                "out_bytes": audio_row.out_bytes,
                "error": audio_row.error,
                "elapsed_s": round(audio_row.elapsed_s, 3),
            }
        )
    for video_row in summary.videos:
        files.append(
            {
                "media": "video",
                "source": str(video_row.source.path),
                "status": video_row.status.value,
                "resolution": video_row.resolution,
                "parts": video_row.parts,
                "out": str(video_row.out_path) if video_row.out_path else None,
                "out_bytes": video_row.out_bytes,
                "error": video_row.error,
                "elapsed_s": round(video_row.elapsed_s, 3),
            }
        )
    total_in = sum(r.source.size_bytes for r in summary.images)
    total_out = sum(r.out_bytes or 0 for r in summary.images)
    data = {
        "tool_version": "0.4.3",
        "started_at": datetime.now(UTC).isoformat(),
        "input": str(input_path),
        "output": str(output_path),
        "settings": {
            "media": settings.media,
            "effort": settings.effort,
            "image_target_bytes": settings.image_target_bytes,
            "image_format": settings.image_format,
            "video_resolution": settings.video_resolution,
        },
        "media": settings.media,
        "totals": {
            "found": len(summary.images),
            "ignored_by_extension": summary.ignored_by_extension,
            "image_bytes_in": total_in,
            "image_bytes_out": total_out,
            "by_status": {
                status.value: sum(1 for r in summary.images if r.status is status)
                for status in {r.status for r in summary.images}
            },
        },
        "files": files,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
