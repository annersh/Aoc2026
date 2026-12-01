"""Advent of Code runner.

Each day lives in its own folder:

    DayN/
        part1.py        -> def solve(data): ...
        part2.py        -> def solve(data): ...
        input.txt
        test_input.txt

A part file can set ``INPUT = "text"`` to get the whole input as one string.
The default is ``INPUT = "lines"``, which gives a list of lines without newlines.

Usage:
    python main.py                 # interactive menu
    python main.py run 1 2 --test  # day 1, part 2, test input
    python main.py run 3           # day 3, both parts, real input
    python main.py new 4           # create Day4 with template files
"""

import importlib.util
import time
from pathlib import Path
from typing import Annotated, Any, Optional

import questionary
import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.traceback import install as install_rich_traceback

ROOT = Path(__file__).parent
DAYS = range(1, 13)
PARTS = (1, 2)

console = Console()
install_rich_traceback(show_locals=False)
app = typer.Typer(
    help="Run Advent of Code solutions.",
    add_completion=False,
    invoke_without_command=True,
)

PART_TEMPLATE = '''\
# "lines" -> list of lines (no trailing newlines), "text" -> whole input as one string
INPUT = "lines"


def solve(data):
    pass
'''


# ---------------------------------------------------------------- input --

def day_dir(day: int) -> Path:
    return ROOT / f"Day{day}"


def input_path(day: int, test: bool) -> Path:
    return day_dir(day) / ("test_input.txt" if test else "input.txt")


def get_input(day: int, test: bool = False) -> str:
    return input_path(day, test).read_text().rstrip("\n")


def get_input_lines(day: int, test: bool = False) -> list[str]:
    return get_input(day, test).splitlines()


# -------------------------------------------------------------- solving --

def load_part(day: int, part: int):
    path = day_dir(day) / f"part{part}.py"
    if not path.exists():
        raise FileNotFoundError(f"Fant ikke {path.relative_to(ROOT)}")
    spec = importlib.util.spec_from_file_location(f"day{day}_part{part}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "solve"):
        raise AttributeError(f"{path.relative_to(ROOT)} mangler en solve(data)-funksjon")
    return module


def run_part(day: int, part: int, test: bool) -> tuple[Any, float, str]:
    module = load_part(day, part)
    mode = getattr(module, "INPUT", "lines")
    if mode not in ("lines", "text"):
        raise ValueError(f'INPUT må være "lines" eller "text", ikke {mode!r}')
    data = get_input_lines(day, test) if mode == "lines" else get_input(day, test)

    start = time.perf_counter()
    answer = module.solve(data)
    elapsed = time.perf_counter() - start
    return answer, elapsed, mode


def format_time(seconds: float) -> str:
    if seconds < 1e-3:
        return f"{seconds * 1e6:.0f} µs"
    if seconds < 1:
        return f"{seconds * 1e3:.1f} ms"
    return f"{seconds:.2f} s"


def run_and_show(day: int, parts: list[int], test: bool) -> None:
    source = "test_input.txt" if test else "input.txt"
    path = input_path(day, test)
    if not path.exists():
        console.print(f"[red]Fant ikke {path.relative_to(ROOT)}[/red]")
        raise typer.Exit(1)

    table = Table(show_header=True, header_style="bold", expand=False)
    table.add_column("Del", justify="center")
    table.add_column("Svar", style="bold green")
    table.add_column("Input", style="dim")
    table.add_column("Tid", justify="right", style="cyan")

    for part in parts:
        with console.status(f"Kjører dag {day}, del {part}…", spinner="christmas"):
            try:
                answer, elapsed, mode = run_part(day, part, test)
            except (FileNotFoundError, AttributeError, ValueError) as e:
                table.add_row(str(part), f"[red]{e}[/red]", "", "")
                continue
            except Exception:
                console.print(f"[red bold]Feil i dag {day}, del {part}:[/red bold]")
                console.print_exception()
                table.add_row(str(part), "[red]krasjet[/red]", "", "")
                continue

        shown = "[yellow]None – ikke løst ennå?[/yellow]" if answer is None else str(answer)
        table.add_row(str(part), shown, mode, format_time(elapsed))

    title = f"🎄 Dag {day}" + ("  [yellow](test)[/yellow]" if test else "")
    console.print(Panel(table, title=title, subtitle=source, border_style="green", expand=False))


# ------------------------------------------------------------ commands --

def available_days() -> list[int]:
    return [d for d in DAYS if day_dir(d).is_dir()]


def interactive() -> None:
    days = available_days()
    if not days:
        console.print("[yellow]Ingen DayN-mapper funnet. Lag en med [bold]python main.py new 1[/bold][/yellow]")
        raise typer.Exit()

    day = questionary.select(
        "Hvilken dag?",
        choices=[questionary.Choice(f"Dag {d}", value=d) for d in days],
        default=None,
    ).ask()
    if day is None:
        raise typer.Exit()

    part = questionary.select(
        "Hvilken del?",
        choices=[
            questionary.Choice("Begge", value=0),
            questionary.Choice("Del 1", value=1),
            questionary.Choice("Del 2", value=2),
        ],
    ).ask()
    if part is None:
        raise typer.Exit()

    test = questionary.confirm("Bruk test-input?", default=True).ask()
    if test is None:
        raise typer.Exit()

    run_and_show(day, list(PARTS) if part == 0 else [part], test)


@app.callback()
def main(ctx: typer.Context) -> None:
    """Without a command an interactive menu is shown."""
    if ctx.invoked_subcommand is None:
        interactive()


@app.command()
def run(
    day: Annotated[int, typer.Argument(min=1, max=12, help="Dag (1-12)")],
    part: Annotated[Optional[int], typer.Argument(min=1, max=2, help="Del (1-2). Utelat for begge.")] = None,
    test: Annotated[bool, typer.Option("--test", "-t", help="Bruk test_input.txt")] = False,
) -> None:
    """Run one or both parts of a day."""
    run_and_show(day, list(PARTS) if part is None else [part], test)


@app.command()
def new(day: Annotated[int, typer.Argument(min=1, max=12, help="Dag (1-12)")]) -> None:
    """Create DayN/ with part files and empty input files (keeps existing files)."""
    folder = day_dir(day)
    folder.mkdir(exist_ok=True)
    created = []
    for name, content in [
        ("part1.py", PART_TEMPLATE),
        ("part2.py", PART_TEMPLATE),
        ("input.txt", ""),
        ("test_input.txt", ""),
    ]:
        path = folder / name
        if not path.exists() or (name.endswith(".py") and path.stat().st_size == 0):
            path.write_text(content)
            created.append(name)
    if created:
        console.print(f"[green]Lagde i {folder.name}/:[/green] " + ", ".join(created))
    else:
        console.print(f"[dim]{folder.name}/ finnes allerede med alle filer.[/dim]")


if __name__ == "__main__":
    app()

