"""Typer command surface: argument parsing and dispatch only (spec §5.2)."""

from typing import NoReturn

import typer
from rich.console import Console

from audioconvert import report, tools

app = typer.Typer(
    help=(
        "Convert music to the smallest fully-standard MP3 that matches a 128 kbps CBR LAME encode."
    ),
    no_args_is_help=True,
)

# Stubs take any arguments, so the user sees "not implemented" rather than a usage error.
_STUB_CONTEXT = {"allow_extra_args": True, "ignore_unknown_options": True}


def _not_implemented(command: str) -> NoReturn:
    typer.echo(f"audioconvert {command}: not implemented yet (see todo.md)", err=True)
    raise typer.Exit(code=2)


@app.command(context_settings=_STUB_CONTEXT)
def convert() -> None:
    """Convert music files or folders to MP3."""
    _not_implemented("convert")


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
