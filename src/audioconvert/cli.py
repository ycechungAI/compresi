"""Typer command surface: argument parsing and dispatch only (spec §5.2)."""

import logging
import sys
from pathlib import Path
from typing import Literal, NoReturn

import typer
from rich.console import Console

from audioconvert import report, runner, tools
from audioconvert.config import Settings
from audioconvert.errors import MissingToolError
from audioconvert.models import Status

app = typer.Typer(
    help=(
        "Compress music to the smallest fully-standard MP3 at 128 kbps quality, "
        "and images to the highest quality within 1 MB (v0.2)."
    ),
    no_args_is_help=True,
)

_STUB_CONTEXT = {"allow_extra_args": True, "ignore_unknown_options": True}


def _not_implemented(command: str) -> NoReturn:
    typer.echo(f"audioconvert {command}: not implemented yet (see todo.md)", err=True)
    raise typer.Exit(code=2)


Media = Literal["audio", "images", "pdf", "video", "auto"]
Effort = Literal["fast", "normal", "max"]
ImageFormat = Literal["jpeg", "png", "webp"]
VideoResolution = Literal["psp", "480pw", "480p", "480pd", "720p", "720pw"]
VideoScaleMode = Literal["pad", "crop", "stretch"]
VideoProfile = Literal["auto", "main", "baseline"]


@app.command()
def convert(
    input: Path = typer.Argument(..., exists=True, help="A file or a folder."),
    output: Path | None = typer.Option(None, "-o", "--output"),
    recursive: bool = typer.Option(False, "-r", "--recursive"),
    media: Media = typer.Option(
        "audio", "--media", help="audio, images, pdf, video, or auto (all media)"
    ),
    effort: Effort = typer.Option("normal", "--effort"),
    jobs: int | None = typer.Option(None, "-j", "--jobs"),
    uncertain: Literal["skip", "convert"] = typer.Option("skip", "--uncertain"),
    force_music: bool = typer.Option(False, "--force-music"),
    min_duration: float = typer.Option(15.0, "--min-duration"),
    art: Literal["keep", "shrink", "drop"] = typer.Option("shrink", "--art"),
    tags: Literal["essential", "all", "none"] = typer.Option("essential", "--tags"),
    compat: Literal["standard", "strict"] = typer.Option("standard", "--compat"),
    mp3_reencode_above: int = typer.Option(160, "--mp3-reencode-above"),
    include_video: bool = typer.Option(False, "--include-video"),
    probe_all: bool = typer.Option(False, "--probe-all"),
    follow_symlinks: bool = typer.Option(False, "--follow-symlinks"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    force: bool = typer.Option(False, "--force"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    report_path: Path | None = typer.Option(None, "--report"),
    classifier: Literal["ced", "heuristic"] = typer.Option("ced", "--classifier"),
    eps_mean: float = typer.Option(0.02, "--eps-mean"),
    eps_min: float = typer.Option(0.08, "--eps-min"),
    image_format: ImageFormat = typer.Option("jpeg", "--image-format"),
    image_width: int | None = typer.Option(None, "--image-width"),
    image_height: int | None = typer.Option(None, "--image-height"),
    image_min_side: int = typer.Option(1024, "--image-min-side"),
    pdf_quality: float | None = typer.Option(None, "--pdf-quality", min=0.1, max=1.0),
    pdf_dpi: int | None = typer.Option(None, "--pdf-dpi", min=36, max=600),
    video_resolution: VideoResolution = typer.Option("psp", "--video-resolution"),
    video_scale_mode: VideoScaleMode = typer.Option("pad", "--video-scale-mode"),
    video_profile: VideoProfile = typer.Option(
        "auto",
        "--video-profile",
        help="H.264 profile: auto (detect from source), main, or baseline.",
    ),
    video_crf: int | None = typer.Option(None, "--video-crf", min=0, max=51),
    video_preset: str | None = typer.Option(None, "--video-preset"),
    video_audio_bitrate: str = typer.Option("128k", "--video-audio-bitrate"),
    video_max_part_minutes: float | None = typer.Option(
        None,
        "--video-max-part-minutes",
        min=0.0,
        help="Split videos longer than N minutes (default: 120 for psp, 0/off for 480p and 720p).",
    ),
    video_subtitles: bool = typer.Option(True, "--video-subtitles/--no-video-subtitles"),
    video_threads: int | None = typer.Option(None, "--video-threads", min=1),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
    quiet: bool = typer.Option(False, "-q", "--quiet"),
) -> None:
    """Discover, route and compress files. `--media auto` does images, PDFs, audio, then video."""
    if verbose and quiet:
        raise typer.BadParameter("--verbose and --quiet are mutually exclusive")
    settings = Settings(
        recursive=recursive,
        follow_symlinks=follow_symlinks,
        probe_all=probe_all,
        include_video=include_video,
        classifier=classifier,
        min_duration_s=min_duration,
        uncertain_policy=uncertain,
        force_music=force_music,
        effort=effort,
        eps_mean=eps_mean,
        eps_min=eps_min,
        art=art,
        tags=tags,
        compat=compat,
        mp3_reencode_above_kbps=mp3_reencode_above,
        media=media,
        image_format=image_format,
        image_width=image_width,
        image_height=image_height,
        image_min_side=image_min_side,
        pdf_quality=pdf_quality,
        pdf_max_dpi=pdf_dpi,
        video_resolution=video_resolution,
        video_scale_mode=video_scale_mode,
        video_profile=video_profile,
        video_crf=video_crf,
        video_preset=video_preset,
        video_audio_bitrate=video_audio_bitrate,
        video_max_part_minutes=video_max_part_minutes,
        video_burn_subtitles=video_subtitles,
        video_threads=video_threads,
        jobs=jobs if jobs is not None else Settings().jobs,
        overwrite=overwrite,
        force=force,
        dry_run=dry_run,
    )
    source = input.resolve()
    if output is None:
        if source.is_file():
            out = source.parent
        else:
            suffix = "_mp3" if media == "audio" else "_compressed"
            out = source.with_name(source.name + suffix)
    else:
        out = output.resolve()
    if dry_run:
        typer.echo(f"dry run: would compress {media} from {source} into {out}")
        return
    pkg_logger = logging.getLogger("audioconvert")
    verbose_handler: logging.Handler | None = None
    prev_level = pkg_logger.level
    if verbose:
        verbose_handler = logging.StreamHandler(sys.stdout)
        verbose_handler.setFormatter(logging.Formatter("%(message)s"))
        pkg_logger.addHandler(verbose_handler)
        pkg_logger.setLevel(logging.INFO)
    try:
        summary = runner.run_convert(source, out, settings)
    except NotImplementedError as exc:
        typer.echo(f"audioconvert convert: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    except MissingToolError as exc:
        typer.echo(f"audioconvert convert: {exc}", err=True)
        raise typer.Exit(code=3) from exc
    finally:
        if verbose_handler is not None:
            pkg_logger.removeHandler(verbose_handler)
            pkg_logger.setLevel(prev_level)
    report.render_convert(summary, Console())
    if report_path is not None:
        report.write_report(summary, settings, source, out, report_path)
    if (
        any(r.status is Status.ERROR for r in summary.images)
        or any(r.status is Status.ERROR for r in summary.pdfs)
        or any(r.status is Status.ERROR for r in summary.audio)
        or any(r.status is Status.ERROR for r in summary.videos)
    ):
        raise typer.Exit(code=1)


@app.command(context_settings=_STUB_CONTEXT)
def classify() -> None:
    """Classify files as music or not, without converting."""
    _not_implemented("classify")


@app.command()
def doctor() -> None:
    """Check external tools and Python dependencies. Exit 3 if a required one is missing."""
    checks = tools.check_environment()
    missing = tools.missing_required(checks)
    report.render_doctor(checks, missing, Console())
    if missing:
        raise typer.Exit(code=3)


@app.command(name="train-predictor", context_settings=_STUB_CONTEXT)
def train_predictor() -> None:
    """Train the optional learned V predictor."""
    _not_implemented("train-predictor")


@app.command(context_settings=_STUB_CONTEXT)
def bench() -> None:
    """Run the compression benchmark."""
    _not_implemented("bench")
