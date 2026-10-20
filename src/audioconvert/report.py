"""Rich rendering for `audioconvert doctor` (spec §5.2, §15). Formatting only, no checks."""

from collections.abc import Sequence

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from audioconvert.models import ToolCheck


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
