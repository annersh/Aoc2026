"""Advent of Code runner.

Each day lives in its own folder:

    DayN/
        part1.py        -> def solve(data): ...
        part2.py        -> def solve(data): ...
        input.txt
        test_input.txt
        tests.toml      -> example inputs with expected answers (see TESTS_TEMPLATE)

A part file can set ``INPUT = "text"`` to get the whole input as one string.
The default is ``INPUT = "lines"``, which gives a list of lines without newlines.

Usage:
    python main.py                 # interactive menu
    python main.py run 1 2 --test  # day 1, part 2, test input
    python main.py run 3           # day 3, both parts, real input
    python main.py test 2          # day 2, every test in tests.toml
    python main.py test            # every day that has a tests.toml
    python main.py add-test 2      # paste a new example into Day2/tests.toml
    python main.py new 4           # create Day4 with template files
"""

import importlib.util
import json
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any, Optional

import questionary
import typer
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.traceback import install as install_rich_traceback

ROOT = Path(__file__).parent
DAYS = range(1, 13)
PARTS = (1, 2)
TESTS_FILE = "tests.toml"
TEST_KEYS = {"name", "input", "file", "part1", "part2", "parts"}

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

TESTS_TEMPLATE = """\
# Tester for dag {day}. Kjør:  python main.py test {day}
# Legg til nye:              python main.py add-test {day}   (eller skriv dem inn her)
#
# Hver [[test]] er én input med forventede svar. Legg til så mange du vil.
#   name  = "Eksempel 1"         valgfritt navn
#   input = '''...'''            inputen limt rett inn (''' tar teksten bokstavelig)
#   file  = "test_input.txt"     ... eller en fil i Day{day}/ i stedet for input
#   part1 = 42                   forventet svar for del 1 (valgfritt)
#   part2 = "abc"                forventet svar for del 2 (valgfritt)
#   parts = [2]                  hvilke deler som kjøres. Standard: delene som har
#                                forventet svar, eller begge hvis ingen har det.
#
# [[test]]
# name = "Eksempel 1"
# input = '''
# 1 2 3
# 4 5 6
# '''
# part1 = 42
"""


class RunnerError(Exception):
    """A problem with the setup (missing file, no solve(), bad INPUT), not a crash in solve()."""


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
        raise RunnerError(f"Fant ikke {path.relative_to(ROOT)}")
    spec = importlib.util.spec_from_file_location(f"day{day}_part{part}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "solve"):
        raise RunnerError(f"{path.relative_to(ROOT)} mangler en solve(data)-funksjon")
    return module


def solve_text(day: int, part: int, text: str) -> tuple[Any, float, str]:
    """Load a fresh copy of the part module and run solve() on ``text``."""
    module = load_part(day, part)
    mode = getattr(module, "INPUT", "lines")
    if mode not in ("lines", "text"):
        raise RunnerError(f'INPUT må være "lines" eller "text", ikke {mode!r}')
    data = text.splitlines() if mode == "lines" else text

    start = time.perf_counter()
    answer = module.solve(data)
    elapsed = time.perf_counter() - start
    return answer, elapsed, mode


def run_part(day: int, part: int, test: bool) -> tuple[Any, float, str]:
    return solve_text(day, part, get_input(day, test))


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
            except RunnerError as e:
                table.add_row(str(part), f"[red]{escape(str(e))}[/red]", "", "")
                continue
            except Exception:
                console.print(f"[red bold]Feil i dag {day}, del {part}:[/red bold]")
                console.print_exception()
                table.add_row(str(part), "[red]krasjet[/red]", "", "")
                continue

        shown = "[yellow]None – ikke løst ennå?[/yellow]" if answer is None else escape(str(answer))
        table.add_row(str(part), shown, mode, format_time(elapsed))

    title = f"🎄 Dag {day}" + ("  [yellow](test)[/yellow]" if test else "")
    console.print(Panel(table, title=title, subtitle=source, border_style="green", expand=False))


# ---------------------------------------------------------------- tests --

@dataclass
class TestCase:
    name: str
    text: str
    expected: dict[int, Any] = field(default_factory=dict)
    parts: list[int] = field(default_factory=lambda: list(PARTS))


@dataclass
class TestSummary:
    passed: int = 0
    failed: int = 0
    unchecked: int = 0

    def __iadd__(self, other: "TestSummary") -> "TestSummary":
        self.passed += other.passed
        self.failed += other.failed
        self.unchecked += other.unchecked
        return self

    def describe(self) -> str:
        bits = [f"[green]{self.passed} bestått[/green]"]
        if self.failed:
            bits.append(f"[red]{self.failed} feilet[/red]")
        if self.unchecked:
            bits.append(f"[yellow]{self.unchecked} uten fasit[/yellow]")
        return " · ".join(bits)


def tests_path(day: int) -> Path:
    return day_dir(day) / TESTS_FILE


def load_tests(day: int) -> list[TestCase]:
    """Parse DayN/tests.toml. Raises RunnerError with a readable message on mistakes."""
    path = tests_path(day)
    rel = path.relative_to(ROOT)
    try:
        raw = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        raise RunnerError(f"Ugyldig TOML i {rel}: {e}") from None

    extra = set(raw) - {"test"}
    if extra:
        raise RunnerError(f"{rel}: ukjent nøkkel {', '.join(sorted(extra))} (alt skal ligge under [[test]])")
    entries = raw.get("test", [])
    if not isinstance(entries, list):
        raise RunnerError(f"{rel}: bruk [[test]] med doble klammer for hver test")

    cases = []
    for i, entry in enumerate(entries, 1):
        name = str(entry.get("name", f"#{i}"))
        where = f"{rel}, test {name!r}"

        unknown = set(entry) - TEST_KEYS
        if unknown:
            raise RunnerError(f"{where}: ukjent felt {', '.join(sorted(unknown))}")
        if ("input" in entry) == ("file" in entry):
            raise RunnerError(f"{where}: trenger enten input eller file (ikke begge)")

        if "file" in entry:
            file = day_dir(day) / entry["file"]
            if not file.exists():
                raise RunnerError(f"{where}: fant ikke {file.relative_to(ROOT)}")
            text = file.read_text()
        else:
            text = entry["input"]
            if not isinstance(text, str):
                raise RunnerError(f"{where}: input må være en tekst ('''...''')")

        expected = {p: entry[f"part{p}"] for p in PARTS if f"part{p}" in entry}
        parts = entry.get("parts") or sorted(expected) or list(PARTS)
        if not isinstance(parts, list) or any(p not in PARTS for p in parts):
            raise RunnerError(f"{where}: parts må være en liste med 1 og/eller 2")

        cases.append(TestCase(name, text.rstrip("\n"), expected, sorted(set(parts))))
    return cases


def answers_match(answer: Any, expected: Any) -> bool:
    return answer is not None and str(answer).strip() == str(expected).strip()


def run_tests(day: int, only_part: Optional[int] = None) -> TestSummary:
    """Run every test for a day, print a table and return the counts."""
    summary = TestSummary()
    rel = tests_path(day).relative_to(ROOT)
    try:
        cases = load_tests(day)
    except RunnerError as e:
        console.print(f"[red]{escape(str(e))}[/red]")
        summary.failed += 1
        return summary

    jobs = [(case, p) for case in cases for p in case.parts if only_part in (None, p)]
    if not jobs:
        which = f" for del {only_part}" if only_part else ""
        console.print(
            f"[yellow]Ingen tester{which} i {rel}. "
            f"Legg til med [bold]python main.py add-test {day}[/bold][/yellow]"
        )
        return summary

    table = Table(show_header=True, header_style="bold", expand=False)
    table.add_column("", justify="center")
    table.add_column("Test")
    table.add_column("Del", justify="center")
    table.add_column("Svar", style="bold")
    table.add_column("Forventet", style="dim")
    table.add_column("Tid", justify="right", style="cyan")

    for case, part in jobs:
        expected = case.expected.get(part)
        shown_expected = "–" if expected is None else escape(str(expected))
        with console.status(f"Dag {day}, del {part}: {case.name}…", spinner="christmas"):
            try:
                answer, elapsed, _ = solve_text(day, part, case.text)
            except RunnerError as e:
                summary.failed += 1
                table.add_row("💥", escape(case.name), str(part), f"[red]{escape(str(e))}[/red]", shown_expected, "")
                continue
            except Exception:
                console.print(f"[red bold]Feil i dag {day}, del {part}, test {escape(repr(case.name))}:[/red bold]")
                console.print_exception()
                summary.failed += 1
                table.add_row("💥", escape(case.name), str(part), "[red]krasjet[/red]", shown_expected, "")
                continue

        shown = escape(str(answer))
        if expected is None:
            summary.unchecked += 1
            status, shown = "[yellow]•[/yellow]", f"[yellow]{shown}[/yellow]"
        elif answers_match(answer, expected):
            summary.passed += 1
            status, shown = "[green]✓[/green]", f"[green]{shown}[/green]"
        else:
            summary.failed += 1
            status, shown = "[red]✗[/red]", f"[red]{shown}[/red]"
        table.add_row(status, escape(case.name), str(part), shown, shown_expected, format_time(elapsed))

    border = "red" if summary.failed else "green"
    console.print(Panel(table, title=f"🧪 Dag {day} – tester", subtitle=summary.describe(),
                        border_style=border, expand=False))
    return summary


def toml_text(text: str) -> str:
    """Format a (multi-line) input as a TOML string, literal when possible."""
    if "'''" not in text and "\r" not in text:
        return f"'''\n{text}\n'''"
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "\\r")
    return f'"""\n{escaped}\n"""'


def toml_answer(answer: str) -> str:
    """Write integers as TOML numbers and everything else as strings."""
    try:
        if str(int(answer)) == answer:
            return answer
    except ValueError:
        pass
    return json.dumps(answer, ensure_ascii=False)


def ensure_tests_file(day: int) -> Path:
    path = tests_path(day)
    if not path.exists():
        path.write_text(TESTS_TEMPLATE.format(day=day))
    return path


# ------------------------------------------------------------ commands --

def available_days() -> list[int]:
    return [d for d in DAYS if day_dir(d).is_dir()]


def days_with_tests() -> list[int]:
    return [d for d in available_days() if tests_path(d).exists()]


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

    sources = []
    if tests_path(day).exists():
        sources.append(questionary.Choice(f"Tester ({TESTS_FILE})", value="tests"))
    sources += [
        questionary.Choice("test_input.txt", value="test"),
        questionary.Choice("input.txt", value="real"),
    ]
    source = questionary.select("Hvilken input?", choices=sources).ask()
    if source is None:
        raise typer.Exit()

    if source == "tests":
        run_tests(day, None if part == 0 else part)
    else:
        run_and_show(day, list(PARTS) if part == 0 else [part], source == "test")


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


@app.command("test")
def test_cmd(
    day: Annotated[Optional[int], typer.Argument(min=1, max=12, help="Dag (1-12). Utelat for alle dager med tester.")] = None,
    part: Annotated[Optional[int], typer.Argument(min=1, max=2, help="Del (1-2). Utelat for begge.")] = None,
) -> None:
    """Run the tests in DayN/tests.toml and compare with the expected answers."""
    if day is None:
        days = days_with_tests()
        if not days:
            console.print(f"[yellow]Ingen dager har {TESTS_FILE} ennå. Lag en med [bold]python main.py add-test N[/bold][/yellow]")
            raise typer.Exit()
    else:
        if not tests_path(day).exists():
            console.print(
                f"[yellow]Fant ikke {tests_path(day).relative_to(ROOT)}. "
                f"Lag en med [bold]python main.py add-test {day}[/bold][/yellow]"
            )
            raise typer.Exit(1)
        days = [day]

    total = TestSummary()
    for d in days:
        total += run_tests(d, part)
    if len(days) > 1:
        console.print(f"Totalt: {total.describe()}")
    if total.failed:
        raise typer.Exit(1)


@app.command("add-test")
def add_test(day: Annotated[int, typer.Argument(min=1, max=12, help="Dag (1-12)")]) -> None:
    """Paste an example input and its expected answers into DayN/tests.toml."""
    if not day_dir(day).is_dir():
        console.print(f"[red]Fant ikke Day{day}/. Lag den med [bold]python main.py new {day}[/bold][/red]")
        raise typer.Exit(1)
    path = ensure_tests_file(day)

    try:
        count = len(load_tests(day))
    except RunnerError:
        count = 0

    name = questionary.text("Navn på testen:", default=f"Eksempel {count + 1}").ask()
    if name is None:
        raise typer.Exit()
    text = questionary.text(
        "Lim inn inputen:",
        multiline=True,
        instruction="(Esc og så Enter for å lagre)\n",
    ).ask()
    if text is None:
        raise typer.Exit()
    text = text.strip("\n")
    if not text.strip():
        console.print("[red]Inputen er tom, ingenting lagret.[/red]")
        raise typer.Exit(1)

    answers = {}
    for p in PARTS:
        answer = questionary.text(f"Forventet svar for del {p} (tomt hvis ukjent):").ask()
        if answer is None:
            raise typer.Exit()
        if answer.strip():
            answers[p] = answer.strip()

    name = name.strip() or f"Eksempel {count + 1}"
    lines = ["[[test]]", f"name = {json.dumps(name, ensure_ascii=False)}", f"input = {toml_text(text)}"]
    lines += [f"part{p} = {toml_answer(a)}" for p, a in answers.items()]
    if not answers:
        lines.append("# part1 = ...")

    existing = path.read_text()
    separator = "" if not existing or existing.endswith("\n\n") else ("\n" if existing.endswith("\n") else "\n\n")
    path.write_text(existing + separator + "\n".join(lines) + "\n")

    try:
        load_tests(day)
    except RunnerError as e:
        console.print(f"[red]Lagret, men {path.relative_to(ROOT)} er nå ugyldig: {escape(str(e))}[/red]")
        raise typer.Exit(1)
    console.print(f"[green]La til {escape(repr(name))} i {path.relative_to(ROOT)}.[/green] "
                  f"Kjør med [bold]python main.py test {day}[/bold]")


@app.command()
def new(day: Annotated[int, typer.Argument(min=1, max=12, help="Dag (1-12)")]) -> None:
    """Create DayN/ with part files, empty input files and tests.toml (keeps existing files)."""
    folder = day_dir(day)
    folder.mkdir(exist_ok=True)
    created = []
    for name, content in [
        ("part1.py", PART_TEMPLATE),
        ("part2.py", PART_TEMPLATE),
        ("input.txt", ""),
        ("test_input.txt", ""),
        (TESTS_FILE, TESTS_TEMPLATE.format(day=day)),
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
