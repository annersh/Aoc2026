"""Advent of Code runner.

Each day lives in its own folder:

    DayN/
        part1.py        -> def solve(data): ...
        part2.py        -> def solve(data): ...
        input.txt
        test_input.txt
        tests.toml      -> example inputs with expected answers (see TESTS_TEMPLATE)
        part1.md        -> the puzzle text (optional), shown in the menu and by `read`
        part2.md

A part file can set ``INPUT = "text"`` to get the whole input as one string.
The default is ``INPUT = "lines"``, which gives a list of lines without newlines.
Every function named ``solve`` or ``solve_<name>`` is a solution. All of them run
side by side unless ``--variant <name>`` picks one.

Usage:
    python main.py                 # interactive menu (everything below, without the typing)
    python main.py read 5          # show the puzzle text in Day5/part1.md and part2.md
    python main.py run 1 2 --test  # day 1, part 2, test input
    python main.py run 3           # day 3, both parts, real input
    python main.py test 2          # day 2, every test in tests.toml
    python main.py test            # every day that has a tests.toml
    python main.py add-test 2      # paste a new example into Day2/tests.toml
    python main.py new 4           # create Day4 with template files
    python main.py debug Day3/part1.py   # run one part with no spinner, for breakpoints

``breakpoint()`` works anywhere in a part file: the spinner stops before pdb opens.
"""

import contextlib
import importlib.util
import json
import os
import pdb
import re
import sys
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from enum import Enum
from typing import Annotated, Any, Optional

import questionary
import typer
from rich import box
from rich.align import Align
from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.padding import Padding
from rich.panel import Panel
from rich.table import Table
from rich.traceback import install as install_rich_traceback

ROOT = Path(__file__).parent
YEAR = ROOT.name if ROOT.name.isdigit() else ""
DAYS = range(1, 13)
PARTS = (1, 2)
MAX_WIDTH = 100  # puzzle text and menu screens are easier to read when they aren't too wide
PUZZLE_HEADING = re.compile(r"^--- (.+?) ---[ \t]*$", re.MULTILINE)  # "--- Day 5: Name ---" as pasted from the site
DAY_TITLE = re.compile(r"Day \d+:\s*(.+)")
TESTS_FILE = "tests.toml"
TEST_KEYS = {"name", "input", "file", "part1", "part2", "parts"}
PART_FILE = re.compile(r"Day(\d+)[/\\]part(\d)\.py$")
SOLVE_NAME = re.compile(r"solve(_\w+)?")  # solve, solve_2, solve_fast, ... are all solutions

console = Console()
install_rich_traceback(show_locals=False)
app = typer.Typer(
    help="Run Advent of Code solutions.",
    add_completion=False,
    invoke_without_command=True,
    pretty_exceptions_show_locals=False,
)

PART_TEMPLATE = '''\
# "lines" -> list of lines (no trailing newlines), "text" -> whole input as one string
INPUT = "lines"
# Want to compare solutions? Add solve_2(data), solve_fast(data), ... next to solve().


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


# ------------------------------------------------------------ debugging --

_status = None  # the spinner on screen right now, so breakpoint() can stop it


def debugger_attached() -> bool:
    return sys.gettrace() is not None or "debugpy" in sys.modules or "pydevd" in sys.modules


@contextlib.contextmanager
def busy(message: str):
    """Show a spinner while solve() runs. Skipped under a debugger, where it would get in the way."""
    global _status
    if debugger_attached():
        yield
        return
    with console.status(message, spinner="christmas") as status:
        _status = status
        try:
            yield
        finally:
            _status = None


def _breakpointhook(*args, **kwargs):
    """breakpoint() that stops the spinner first, so pdb gets a clean terminal."""
    if _status is not None:
        _status.stop()
    if os.environ.get("PYTHONBREAKPOINT", "") not in ("", "pdb.set_trace"):
        return sys.__breakpointhook__(*args, **kwargs)
    pdb.Pdb().set_trace(sys._getframe(1))


if sys.breakpointhook is sys.__breakpointhook__:  # leave debugpy's own hook alone
    sys.breakpointhook = _breakpointhook


# ---------------------------------------------------------------- input --

def day_dir(day: int) -> Path:
    return ROOT / f"Day{day}"


def input_path(day: int, test: bool) -> Path:
    return day_dir(day) / ("test_input.txt" if test else "input.txt")


def get_input(day: int, test: bool = False) -> str:
    return input_path(day, test).read_text().rstrip("\n")


def get_input_lines(day: int, test: bool = False) -> list[str]:
    return get_input(day, test).splitlines()


def has_content(path: Path) -> bool:
    return path.exists() and bool(path.read_text().strip())


# --------------------------------------------------------- puzzle text --

def puzzle_path(day: int, part: int) -> Path:
    """DayN/partM.md, or the older Story/Puzzle_dayN_partM.md if only that one exists."""
    path = day_dir(day) / f"part{part}.md"
    legacy = ROOT / "Story" / f"Puzzle_day{day}_part{part}.md"
    return legacy if legacy.exists() and not path.exists() else path


def puzzle_parts(day: int) -> list[int]:
    return [p for p in PARTS if has_content(puzzle_path(day, p))]


def day_title(day: int) -> str:
    """The puzzle's name, taken from the first line of the part 1 text ("" if unknown)."""
    path = puzzle_path(day, 1)
    if not path.exists():
        return ""
    for line in path.read_text().splitlines():
        if line.strip():
            match = DAY_TITLE.search(line)
            return match[1].strip(" -#*") if match else ""
    return ""


def content_width() -> int:
    return min(console.width, MAX_WIDTH)


def puzzle_panel(day: int, part: int) -> Panel:
    """The puzzle text rendered as markdown. Text pasted straight from the site gets its heading fixed."""
    path = puzzle_path(day, part)
    if not has_content(path):
        raise RunnerError(
            f"Fant ingen oppgavetekst for dag {day}, del {part}. Lim den inn i Day{day}/part{part}.md"
        )
    text = PUZZLE_HEADING.sub(lambda m: f"# {m[1]}", path.read_text())
    return Panel(
        Markdown(text, code_theme="monokai", inline_code_theme="monokai"),
        title=f"📖 Dag {day} – del {part}",
        subtitle=f"[dim]{escape(str(path.relative_to(ROOT)))}[/dim]",
        border_style="green",
        padding=(1, 2),
        width=content_width(),
    )


# -------------------------------------------------------------- solving --

def load_part(day: int, part: int):
    path = day_dir(day) / f"part{part}.py"
    if not path.exists():
        raise RunnerError(f"Fant ikke {path.relative_to(ROOT)}")
    spec = importlib.util.spec_from_file_location(f"day{day}_part{part}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not find_variants(module):
        raise RunnerError(f"{path.relative_to(ROOT)} mangler en solve(data)-funksjon (eller solve_<navn>)")
    return module


def find_variants(module) -> list[str]:
    """Names of the solutions in a part module: solve and solve_<anything>, in file order."""
    return [
        name for name, obj in vars(module).items()
        if SOLVE_NAME.fullmatch(name) and callable(obj) and getattr(obj, "__module__", None) == module.__name__
    ]


def part_variants(day: int, part: int, wanted: Optional[str] = None) -> list[str]:
    """The solutions to run for a part: all of them, or the one ``wanted`` names ("fast" or "solve_fast")."""
    names = find_variants(load_part(day, part))
    if wanted is None:
        return names
    chosen = [n for n in names if n in (wanted, f"solve_{wanted}")]
    if not chosen:
        raise RunnerError(f"Fant ingen løsning {wanted!r} i Day{day}/part{part}.py (har {', '.join(names)})")
    return chosen


def solve_text(day: int, part: int, text: str, variant: str = "solve") -> tuple[Any, float, str]:
    """Load a fresh copy of the part module and run one of its solutions on ``text``."""
    module = load_part(day, part)
    mode = getattr(module, "INPUT", "lines")
    if mode not in ("lines", "text"):
        raise RunnerError(f'INPUT må være "lines" eller "text", ikke {mode!r}')
    func = getattr(module, variant, None)
    if not callable(func):
        raise RunnerError(f"Day{day}/part{part}.py har ingen {variant}()")
    data = text.splitlines() if mode == "lines" else text

    start = time.perf_counter()
    answer = func(data)
    elapsed = time.perf_counter() - start
    return answer, elapsed, mode


def format_time(seconds: float) -> str:
    if seconds < 1e-3:
        return f"{seconds * 1e6:.0f} µs"
    if seconds < 1:
        return f"{seconds * 1e3:.1f} ms"
    return f"{seconds:.2f} s"


def variants_or_error(day: int, part: int, wanted: Optional[str]) -> tuple[list[str], Optional[str]]:
    """part_variants(), but returns (names, None) or ([], error markup) instead of raising."""
    try:
        return part_variants(day, part, wanted), None
    except RunnerError as e:
        return [], f"[red]{escape(str(e))}[/red]"
    except Exception:
        console.print(f"[red bold]Feil da Day{day}/part{part}.py ble lastet:[/red bold]")
        console.print_exception()
        return [], "[red]krasjet[/red]"


def run_and_show(day: int, parts: list[int], test: bool, variant: Optional[str] = None) -> None:
    source = "test_input.txt" if test else "input.txt"
    path = input_path(day, test)
    if not path.exists():
        console.print(f"[red]Fant ikke {path.relative_to(ROOT)}[/red]")
        raise typer.Exit(1)
    text = get_input(day, test)

    rows = []  # (part, solution, answer markup, input mode, time)
    disagree = []
    for part in parts:
        names, error = variants_or_error(day, part, variant)
        if error:
            rows.append((str(part), "", error, "", ""))
            continue
        answers = set()
        for name in names:
            with busy(f"Kjører dag {day}, del {part} ({name})…"):
                try:
                    answer, elapsed, mode = solve_text(day, part, text, name)
                except RunnerError as e:
                    rows.append((str(part), name, f"[red]{escape(str(e))}[/red]", "", ""))
                    continue
                except Exception:
                    console.print(f"[red bold]Feil i dag {day}, del {part} ({name}):[/red bold]")
                    console.print_exception()
                    rows.append((str(part), name, "[red]krasjet[/red]", "", ""))
                    continue
            answers.add(str(answer))
            shown = "[yellow]None – ikke løst ennå?[/yellow]" if answer is None else escape(str(answer))
            rows.append((str(part), name, shown, mode, format_time(elapsed)))
        if len(answers) > 1:
            disagree.append(part)

    show_variants = any(row[1] not in ("", "solve") for row in rows)
    table = Table(show_header=True, header_style="bold", expand=False)
    table.add_column("Del", justify="center")
    if show_variants:
        table.add_column("Løsning")
    table.add_column("Svar", style="bold green")
    table.add_column("Input", style="dim")
    table.add_column("Tid", justify="right", style="cyan")
    for part, name, shown, mode, elapsed in rows:
        table.add_row(part, *([name] if show_variants else []), shown, mode, elapsed)

    title = f"🎄 Dag {day}" + ("  [yellow](test)[/yellow]" if test else "")
    console.print(Panel(table, title=title, subtitle=source, border_style="green", expand=False))
    for part in disagree:
        console.print(f"[yellow]⚠ Løsningene for del {part} gir ulike svar.[/yellow]")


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


def run_tests(day: int, only_part: Optional[int] = None, variant: Optional[str] = None) -> TestSummary:
    """Run every test (with every solution) for a day, print a table and return the counts."""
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

    rows = []  # (status, test, part, solution, answer, expected, time)
    variants = {}
    for part in sorted({p for _, p in jobs}):
        variants[part], error = variants_or_error(day, part, variant)
        if error:
            summary.failed += 1
            rows.append(("💥", "", str(part), "", error, "", ""))

    for case, part in jobs:
        expected = case.expected.get(part)
        shown_expected = "–" if expected is None else escape(str(expected))
        for name in variants[part]:
            cells = (escape(case.name), str(part), name)
            with busy(f"Dag {day}, del {part}, {name}: {case.name}…"):
                try:
                    answer, elapsed, _ = solve_text(day, part, case.text, name)
                except RunnerError as e:
                    summary.failed += 1
                    rows.append(("💥", *cells, f"[red]{escape(str(e))}[/red]", shown_expected, ""))
                    continue
                except Exception:
                    console.print(f"[red bold]Feil i dag {day}, del {part} ({name}), "
                                  f"test {escape(repr(case.name))}:[/red bold]")
                    console.print_exception()
                    summary.failed += 1
                    rows.append(("💥", *cells, "[red]krasjet[/red]", shown_expected, ""))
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
            rows.append((status, *cells, shown, shown_expected, format_time(elapsed)))

    show_variants = any(row[3] not in ("", "solve") for row in rows)
    table = Table(show_header=True, header_style="bold", expand=False)
    table.add_column("", justify="center")
    table.add_column("Test")
    table.add_column("Del", justify="center")
    if show_variants:
        table.add_column("Løsning")
    table.add_column("Svar", style="bold")
    table.add_column("Forventet", style="dim")
    table.add_column("Tid", justify="right", style="cyan")
    for status, test, part, name, shown, shown_expected, elapsed in rows:
        table.add_row(status, test, part, *([name] if show_variants else []), shown, shown_expected, elapsed)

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


def count_tests(day: int) -> Optional[int]:
    """Number of tests in DayN/tests.toml: 0 if there is no file, None if the file is invalid."""
    if not tests_path(day).exists():
        return 0
    try:
        return len(load_tests(day))
    except RunnerError:
        return None


def run_all_tests(days: list[int], part: Optional[int] = None, variant: Optional[str] = None) -> TestSummary:
    total = TestSummary()
    for d in days:
        total += run_tests(d, part, variant)
    if len(days) > 1:
        console.print(f"Totalt: {total.describe()}")
    return total


def create_day(day: int) -> None:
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


def add_test_flow(day: int) -> None:
    """Ask for an example input and its expected answers, and append them to DayN/tests.toml."""
    if not day_dir(day).is_dir():
        console.print(f"[red]Fant ikke Day{day}/. Lag den med [bold]python main.py new {day}[/bold][/red]")
        raise typer.Exit(1)
    path = ensure_tests_file(day)

    try:
        count = len(load_tests(day))
    except RunnerError:
        count = 0

    name = questionary.text("Navn på testen:", default=f"Eksempel {count + 1}", style=MENU_STYLE, qmark="🎄").ask()
    if name is None:
        raise typer.Exit()
    text = questionary.text(
        "Lim inn inputen:",
        multiline=True,
        instruction="(Esc og så Enter for å lagre)\n",
        style=MENU_STYLE,
        qmark="🎄",
    ).ask()
    if text is None:
        raise typer.Exit()
    text = text.strip("\n")
    if not text.strip():
        console.print("[red]Inputen er tom, ingenting lagret.[/red]")
        raise typer.Exit(1)

    answers = {}
    for p in PARTS:
        answer = questionary.text(f"Forventet svar for del {p} (tomt hvis ukjent):", style=MENU_STYLE, qmark="🎄").ask()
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


class Source(str, Enum):
    auto = "auto"
    tests = "tests"
    test = "test"
    real = "real"


def resolve_target(target: str, part: Optional[int]) -> tuple[int, int]:
    """Turn "Day3/part1.py" (any path to a part file) or "3" + part into (day, part)."""
    if target.isdigit():
        day, part = int(target), part or 1
    else:
        match = PART_FILE.search(Path(target).as_posix())
        if not match:
            raise RunnerError(f"{target} er ikke en DayN/part1.py eller DayN/part2.py. Åpne en part-fil og prøv igjen.")
        day, part = int(match[1]), int(match[2])
    if day not in DAYS or part not in PARTS:
        raise RunnerError(f"Dag {day}, del {part} finnes ikke (dag 1-12, del 1-2)")
    return day, part


def debug_inputs(day: int, part: int, source: Source, name: Optional[str]) -> list[tuple[str, str, Any]]:
    """The inputs to debug with, as (label, text, expected answer or None)."""
    if name is not None or source in (Source.auto, Source.tests):
        cases = load_tests(day) if tests_path(day).exists() else []
        cases = [c for c in cases if part in c.parts]
        if name is not None:
            cases = [c for c in cases if name.lower() in c.name.lower()]
            if not cases:
                raise RunnerError(f"Ingen test for del {part} med navn som inneholder {name!r}")
        if cases or source == Source.tests:
            if not cases:
                raise RunnerError(f"Ingen tester for del {part} i {tests_path(day).relative_to(ROOT)}")
            return [(c.name, c.text, c.expected.get(part)) for c in cases]

    test = source != Source.real
    path = input_path(day, test)
    if not has_content(path):
        raise RunnerError(f"{path.relative_to(ROOT)} mangler eller er tom")
    return [(path.name, get_input(day, test), None)]


def debug_flow(day: int, part: int, source: Source = Source.auto, name: Optional[str] = None,
               variant: Optional[str] = None, post_mortem: bool = False) -> None:
    """Run one part with no spinner or tables, so breakpoints and print() work."""
    try:
        runs = debug_inputs(day, part, source, name)
        variants = part_variants(day, part, variant)
    except RunnerError as e:
        console.print(f"[red]{escape(str(e))}[/red]")
        raise typer.Exit(1)

    for (label, text, expected), solution in [(run, v) for run in runs for v in variants]:
        shown_solution = f" · {solution}" if len(variants) > 1 or solution != "solve" else ""
        console.rule(f"[bold]Dag {day}, del {part}[/bold]{shown_solution} · {escape(label)}")
        try:
            answer, elapsed, _ = solve_text(day, part, text, solution)
        except RunnerError as e:
            console.print(f"[red]{escape(str(e))}[/red]")
            raise typer.Exit(1)
        except Exception:
            if not post_mortem:
                raise  # uncaught on purpose, so an attached debugger stops where it crashed
            console.print_exception()
            pdb.post_mortem(sys.exc_info()[2])
            raise typer.Exit(1)

        shown = escape(str(answer))
        if expected is None:
            result = f"Svar: [bold]{shown}[/bold]"
        elif answers_match(answer, expected):
            result = f"[green]✓ Svar: [bold]{shown}[/bold][/green]"
        else:
            result = f"[red]✗ Svar: [bold]{shown}[/bold][/red]  forventet {escape(str(expected))}"
        console.print(f"{result}  [cyan]{format_time(elapsed)}[/cyan]")


# ----------------------------------------------------------------- menu --
#
# `python main.py` with no command. Every screen clears the terminal, shows a header with
# where you are, and offers a list of actions. Nothing here does any work itself: it only
# calls the same functions as the commands further down.

MENU_STYLE = questionary.Style([
    ("qmark", "fg:ansigreen bold"),
    ("question", "bold"),
    ("pointer", "fg:ansigreen bold"),
    ("highlighted", "fg:ansigreen bold"),
    ("answer", "fg:ansigreen"),
    ("instruction", "fg:ansibrightblack"),
    ("separator", "fg:ansibrightblack"),
    ("disabled", "fg:ansibrightblack italic"),
])

Choice = questionary.Choice
_last_parts = "both"  # the menu remembers the last "which part?" answer


def select(message: str, choices: list, default: Any = None) -> Any:
    """An arrow-key menu. Returns the chosen value, or None when cancelled with Ctrl+C."""
    try:
        return questionary.select(
            message, choices=choices, default=default, style=MENU_STYLE,
            qmark="🎄", pointer="❯", instruction="(↑/↓ og Enter)",
        ).unsafe_ask()
    except KeyboardInterrupt:
        return None


def pause() -> None:
    try:
        questionary.press_any_key_to_continue("Trykk en tast for å gå tilbake…", style=MENU_STYLE).unsafe_ask()
    except KeyboardInterrupt:
        pass


def header(*crumbs: str) -> None:
    """Clear the terminal and show the title bar with a breadcrumb trail."""
    console.clear()
    name = f"Advent of Code {YEAR}".strip()
    trail = " › ".join(("Hjem", *crumbs))
    console.print(Panel(
        Align.center(f"🎄 [bold green]{name}[/bold green] 🎄"),
        subtitle=f"[dim]{escape(trail)}[/dim]",
        border_style="green",
        width=content_width(),
    ))
    console.print()


def show_long(renderable) -> None:
    """Show something that may be taller than the terminal: in a pager if it is, else as it is."""
    with console.capture() as capture:
        console.print(renderable)
    if capture.get().count("\n") < console.height - 4:
        console.print(renderable)
        pause()
        return
    less = os.environ.get("LESS")
    if less is not None and "R" not in less:
        os.environ["LESS"] = f"{less} -R"  # let less show colours
    with console.pager(styles=True):
        console.print("[dim]↑/↓ eller mellomrom blar · q går tilbake[/dim]")
        console.print(renderable)


def repeat(crumbs: tuple[str, ...], action) -> None:
    """Run an action on a fresh screen, then offer to run it again (handy while editing a solution)."""
    while True:
        header(*crumbs)
        try:
            action()
        except typer.Exit:
            pass
        except KeyboardInterrupt:
            console.print("[yellow]Avbrutt.[/yellow]")
        console.print()
        again = select("Hva nå?", [Choice("🔁 Kjør på nytt", True), Choice("↩  Tilbake", False)])
        if not again:
            return


def choose_parts() -> Optional[list[int]]:
    global _last_parts
    answer = select(
        "Hvilken del?",
        [Choice("Begge deler", "both"), Choice("Del 1", 1), Choice("Del 2", 2)],
        default=_last_parts,
    )
    if answer is None:
        return None
    _last_parts = answer
    return list(PARTS) if answer == "both" else [answer]


def choose_variant(day: int, parts: list[int]) -> Optional[str]:
    """Ask which solution to run when one part has several. "" means all, None means cancelled."""
    if len(parts) != 1:
        return ""
    try:
        names = part_variants(day, parts[0])
    except Exception:
        return ""  # the run itself reports what is wrong with the file
    if len(names) < 2:
        return ""
    return select("Hvilken løsning?", [Choice("Alle (sammenlign svar og tid)", ""), *[Choice(n, n) for n in names]])


def overview_table(days: list[int]) -> Table:
    """One row per day: its title and which files are in place."""
    table = Table(box=box.SIMPLE_HEAD, header_style="bold", pad_edge=False)
    table.add_column("Dag", justify="right")
    table.add_column("Oppgave")
    table.add_column("Tekst", justify="center")
    table.add_column("Tester", justify="center")
    table.add_column("Input", justify="center")
    for d in days:
        texts = puzzle_parts(d)
        tests = count_tests(d)
        table.add_row(
            str(d),
            escape(day_title(d)) or "[dim]–[/dim]",
            " ".join(f"[green]{p}[/green]" if p in texts else "[dim]·[/dim]" for p in PARTS),
            "[red]ugyldig[/red]" if tests is None else (str(tests) if tests else "[dim]–[/dim]"),
            "[green]✓[/green]" if has_content(input_path(d, False)) else "[dim]–[/dim]",
        )
    return table


def help_screen() -> None:
    header("Hjelp")
    commands = Table(box=box.SIMPLE_HEAD, header_style="bold", pad_edge=False, title="Alt i menyen finnes også som kommando",
                     title_justify="left", title_style="bold green")
    commands.add_column("Kommando", style="cyan", no_wrap=True)
    commands.add_column("Hva den gjør")
    for command, what in [
        ("python main.py", "Denne menyen"),
        ("python main.py read 5 1", "Vis oppgaveteksten (Day5/part1.md)"),
        ("python main.py run 3", "Kjør begge deler på input.txt"),
        ("python main.py run 3 2 -t", "Kjør del 2 på test_input.txt"),
        ("python main.py run 3 1 -v fast", "Kjør bare løsningen solve_fast"),
        ("python main.py test 2", "Kjør testene i Day2/tests.toml"),
        ("python main.py test", "Kjør testene for alle dager"),
        ("python main.py add-test 2", "Lim inn et eksempel med fasit i tests.toml"),
        ("python main.py new 6", "Lag Day6/ med malfiler"),
        ("python main.py debug Day3/part1.py", "Kjør én del uten spinner (--pdb, -i real, -n navn)"),
        ("python main.py <kommando> --help", "Alle valgene for en kommando"),
    ]:
        commands.add_row(command, what)
    console.print(commands)
    console.print(Panel(
        "• Hver del er en fil med [cyan]def solve(data)[/cyan] som returnerer svaret.\n"
        "• [cyan]INPUT = \"lines\"[/cyan] gir en liste med linjer, [cyan]INPUT = \"text\"[/cyan] gir hele inputen som én tekst.\n"
        "• Flere løsninger på samme del? Legg [cyan]solve_fast(data)[/cyan] ved siden av [cyan]solve[/cyan], så kjøres og sammenlignes alle.\n"
        "• [cyan]breakpoint()[/cyan] virker overalt. I VS Code: åpne en part-fil og trykk F5.\n"
        "• Oppgaveteksten leses fra [cyan]DayN/part1.md[/cyan] og [cyan]part2.md[/cyan].",
        title="Tips", title_align="left", border_style="dim", width=content_width(),
    ))
    pause()


def paste_puzzle(day: int, part: int) -> None:
    """Save pasted puzzle text as DayN/partM.md (only offered when there is no text yet)."""
    path = day_dir(day) / f"part{part}.md"
    text = questionary.text(
        f"Lim inn oppgaveteksten for del {part}:",
        multiline=True,
        instruction="(Esc og så Enter for å lagre)\n",
        style=MENU_STYLE,
        qmark="🎄",
    ).ask()
    if text is None or not text.strip():
        console.print("[yellow]Ingenting lagret.[/yellow]")
    else:
        path.write_text(text.strip("\n") + "\n")
        console.print(f"[green]Lagret {path.relative_to(ROOT)}.[/green] Den er vanlig markdown, så du kan pynte på den.")
    pause()


def day_menu(day: int) -> None:
    last = None
    while True:
        title = day_title(day)
        crumb = f"Dag {day}" + (f": {title}" if title else "")
        header(crumb)

        texts = puzzle_parts(day)
        tests = count_tests(day)
        no_real = None if has_content(input_path(day, False)) else "input.txt er tom"
        no_test = None if has_content(input_path(day, True)) else "test_input.txt er tom"
        no_tests = "ingen tester ennå" if tests == 0 else None
        tests_label = "" if tests == 0 else (" (ugyldig tests.toml)" if tests is None else f" ({tests} i {TESTS_FILE})")
        choices = [
            Choice("🚀 Kjør på input.txt", "real", disabled=no_real),
            Choice(f"🧪 Kjør testene{tests_label}", "tests", disabled=no_tests),
            Choice("📝 Kjør på test_input.txt", "test", disabled=no_test),
            questionary.Separator(),
            *[Choice(f"📖 Les oppgaven, del {p}", ("read", p)) for p in texts],
            *[Choice(f"📋 Lim inn oppgavetekst, del {p}", ("paste", p)) for p in PARTS if p not in texts],
            Choice("➕ Legg til en test", "add-test"),
            Choice("🐞 Feilsøk (uten spinner, pdb ved krasj)", "debug"),
            questionary.Separator(),
            Choice("↩  Tilbake", "back"),
        ]
        enabled = [c.value for c in choices if isinstance(c, Choice) and not c.disabled]
        choice = select("Hva vil du gjøre?", choices, default=last if last in enabled else None)
        if choice in (None, "back"):
            return
        last = choice

        if choice in ("real", "test", "tests"):
            parts = choose_parts()
            if parts is None:
                continue
            variant = choose_variant(day, parts)
            if variant is None:
                continue
            variant = variant or None
            if choice == "tests":
                only = parts[0] if len(parts) == 1 else None
                repeat((crumb, "Tester"), lambda: run_tests(day, only, variant))
            else:
                source = "test_input.txt" if choice == "test" else "input.txt"
                repeat((crumb, source), lambda: run_and_show(day, parts, choice == "test", variant))
        elif choice == "add-test":
            repeat((crumb, "Ny test"), lambda: add_test_flow(day))
        elif choice == "debug":
            part = select("Hvilken del?", [Choice("Del 1", 1), Choice("Del 2", 2)])
            if part is None:
                continue
            source = select("Hvilken input?", [
                Choice("Automatisk (testene hvis de finnes, ellers test_input.txt)", Source.auto),
                Choice(f"Testene i {TESTS_FILE}", Source.tests),
                Choice("test_input.txt", Source.test),
                Choice("input.txt", Source.real),
            ])
            if source is None:
                continue
            repeat((crumb, f"Feilsøk del {part}"), lambda: debug_flow(day, part, source, post_mortem=True))
        elif choice[0] == "read":
            header(crumb, f"Oppgave del {choice[1]}")
            show_long(puzzle_panel(day, choice[1]))
        elif choice[0] == "paste":
            header(crumb, f"Oppgavetekst del {choice[1]}")
            paste_puzzle(day, choice[1])


def home_menu() -> None:
    last_day = None
    while True:
        header()
        days = available_days()
        if days:
            console.print(Padding(overview_table(days), (0, 2)))
        else:
            console.print("  [yellow]Ingen dager ennå. Velg «Ny dag» for å komme i gang.[/yellow]\n")

        next_day = next((d for d in DAYS if d not in days), None)
        with_tests = [d for d in days if count_tests(d) != 0]
        choices = []
        for d in days:
            title = day_title(d)
            choices.append(Choice(f"Dag {d}" + (f"  {title}" if title else ""), ("day", d)))
        if days:
            choices.append(questionary.Separator())
        if next_day:
            choices.append(Choice(f"✨ Ny dag (lager Day{next_day}/)", ("new", next_day)))
        choices += [
            Choice("🧪 Kjør alle tester", ("tests", 0), disabled=None if with_tests else "ingen tester ennå"),
            Choice("❓ Hjelp og kommandoer", ("help", 0)),
            Choice("👋 Avslutt", ("quit", 0)),
        ]
        default = ("day", last_day if last_day in days else days[-1]) if days else None
        action, value = select("Hva vil du gjøre?", choices, default=default) or ("quit", 0)

        if action == "quit":
            return
        if action == "new":
            create_day(value)
            action = "day"
        if action == "day":
            last_day = value
            day_menu(value)
        elif action == "tests":
            repeat(("Alle tester",), lambda: run_all_tests(with_tests))
        elif action == "help":
            help_screen()


def interactive() -> None:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        console.print("[yellow]Menyen trenger en interaktiv terminal. "
                      "Se [bold]python main.py --help[/bold] for kommandoene.[/yellow]")
        raise typer.Exit(1)
    home_menu()
    console.clear()
    console.print("🎄 [green]God jul![/green]")


# ------------------------------------------------------------ commands --

VariantOption = Annotated[Optional[str], typer.Option(
    "--variant", "-v", help="Bare én løsning, f.eks. fast for solve_fast. Utelat for alle.")]


@app.callback()
def main(ctx: typer.Context) -> None:
    """Without a command an interactive menu is shown."""
    if ctx.invoked_subcommand is None:
        interactive()


@app.command()
def read(
    day: Annotated[int, typer.Argument(min=1, max=12, help="Dag (1-12)")],
    part: Annotated[Optional[int], typer.Argument(min=1, max=2, help="Del (1-2). Utelat for alle som finnes.")] = None,
) -> None:
    """Show the puzzle text in DayN/part1.md and part2.md, rendered as markdown."""
    try:
        for p in [part] if part else puzzle_parts(day) or [1]:
            console.print(puzzle_panel(day, p))
    except RunnerError as e:
        console.print(f"[red]{escape(str(e))}[/red]")
        raise typer.Exit(1)


@app.command()
def run(
    day: Annotated[int, typer.Argument(min=1, max=12, help="Dag (1-12)")],
    part: Annotated[Optional[int], typer.Argument(min=1, max=2, help="Del (1-2). Utelat for begge.")] = None,
    test: Annotated[bool, typer.Option("--test", "-t", help="Bruk test_input.txt")] = False,
    variant: VariantOption = None,
) -> None:
    """Run one or both parts of a day (every solution in the file, unless --variant)."""
    run_and_show(day, list(PARTS) if part is None else [part], test, variant)


@app.command("test")
def test_cmd(
    day: Annotated[Optional[int], typer.Argument(min=1, max=12, help="Dag (1-12). Utelat for alle dager med tester.")] = None,
    part: Annotated[Optional[int], typer.Argument(min=1, max=2, help="Del (1-2). Utelat for begge.")] = None,
    variant: VariantOption = None,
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

    if run_all_tests(days, part, variant).failed:
        raise typer.Exit(1)


@app.command("add-test")
def add_test(day: Annotated[int, typer.Argument(min=1, max=12, help="Dag (1-12)")]) -> None:
    """Paste an example input and its expected answers into DayN/tests.toml."""
    add_test_flow(day)


@app.command()
def debug(
    target: Annotated[str, typer.Argument(help="Sti til en part-fil (f.eks. Day3/part1.py, i VS Code ${file}), eller et dagnummer")],
    part: Annotated[Optional[int], typer.Argument(min=1, max=2, help="Del, når target er et dagnummer (standard 1)")] = None,
    source: Annotated[Source, typer.Option("--input", "-i", help="auto = tester hvis det finnes, ellers test_input.txt")] = Source.auto,
    name: Annotated[Optional[str], typer.Option("--name", "-n", help="Bare tester med navn som inneholder denne teksten")] = None,
    variant: VariantOption = None,
    post_mortem: Annotated[bool, typer.Option("--pdb", help="Åpne pdb der koden krasjer")] = False,
) -> None:
    """Run one part (every solution in it) with no spinner or tables, so breakpoints and print() work."""
    try:
        day, part = resolve_target(target, part)
    except RunnerError as e:
        console.print(f"[red]{escape(str(e))}[/red]")
        raise typer.Exit(1)
    debug_flow(day, part, source, name, variant, post_mortem)


@app.command()
def new(day: Annotated[int, typer.Argument(min=1, max=12, help="Dag (1-12)")]) -> None:
    """Create DayN/ with part files, empty input files and tests.toml (keeps existing files)."""
    create_day(day)


if __name__ == "__main__":
    app()
