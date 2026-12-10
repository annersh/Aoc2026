# CLAUDE.md

## The one rule: never help with the puzzles

This repo holds the user's own Advent of Code 2026 solutions. **Claude works only on the framework around them**, meaning `main.py`, input handling, tests, terminal output and docs. It never works on the puzzles themselves.

That means:

- Never write, complete, fix, optimise, review or debug code in `DayN/part1.py` / `DayN/part2.py`, not even "just a hint".
- Never explain how to solve a puzzle, which algorithm or data structure to use, or why a solution gives the wrong answer.
- Never work out or reveal answers. Don't compute expected test answers, don't read puzzle inputs or examples to reason about them, and don't fill in `part1`/`part2` values in `tests.toml`. The user enters those from the puzzle text.
- Running the user's solutions to check that the *framework* works is fine. Commenting on what they return is not.
- When checking framework features, use a throwaway day with dummy solutions (for example `sum(int(x) for x in data)`) that has nothing to do with any real puzzle, and delete it afterwards.
- If the user asks for puzzle help, decline politely and remind them of this rule.

### Exception: plain Python-language questions

Claude may explain Python itself when the user asks, even when the question comes from puzzle code (any file in `DayN/`, including helper modules such as `Day5/microwave.py`):

- What an error message or traceback means as a matter of the language (for example a `TypeError` about arguments, a `SyntaxError`, an `ImportError`), and the general rule behind it.
- How a language feature or standard-library tool works (classes, `match`, imports, `if __name__ == "__main__":`, running a file).

Limits: explain with generic examples that have nothing to do with the puzzle, and leave the user to apply it. Still never edit the puzzle files, never rewrite the user's code for them, and never comment on whether the logic or the approach solves the puzzle. If a question is partly about the language and partly about the puzzle, answer only the language part.

The README says the same: the puzzle solutions are written by a human, and only the runner is AI-generated.

## Layout

```
main.py            the runner (typer CLI + questionary menu + rich output)
DayN/
  part1.py         def solve(data): ...   (written by the user)
  part2.py         def solve(data): ...
  input.txt        real puzzle input
  test_input.txt   one ad-hoc example input, used by `run --test`
  tests.toml       any number of example inputs with expected answers
  part1.md         puzzle text (optional), shown by the menu and `read`
  part2.md
```

- Days run from 1 to 12 (`DAYS = range(1, 13)`).
- Each part module may set `INPUT = "lines"` (default: a list of lines without newlines) or `INPUT = "text"` (the whole input as one string). Trailing newlines are always stripped.
- Part modules are loaded fresh with `importlib` on every run (and for every test case and solution), so module-level state doesn't leak between runs.
- **Several solutions per part:** every function named `solve` or `solve_<name>` (regex `SOLVE_NAME`) defined in the part file is a solution. Imported functions don't count. `run`, `test`, `debug` and the menu run all of them in file order, and `-v/--variant NAME` picks one (`fast` or `solve_fast`). The "Løsning" column only appears when a file has a solution other than plain `solve`. `run` warns when the solutions give different answers.

## Commands

```bash
python main.py                 # interactive menu (see "The menu" below)
python main.py read 5          # render Day5/part1.md and part2.md (read 5 1 for one part)
python main.py run 3           # both parts, real input
python main.py run 3 2 -t      # part 2, test_input.txt
python main.py run 3 1 -v fast # only solve_fast (works for run, test and debug)
python main.py test 2          # every test in Day2/tests.toml (exit code 1 if any fail)
python main.py test 2 1        # only part 1
python main.py test            # every day that has a tests.toml
python main.py add-test 2      # paste an example + expected answers, appended to tests.toml
python main.py new 4           # scaffold Day4/ (never overwrites existing files)
python main.py debug Day3/part1.py          # one part, no spinner/tables; inputs = tests, else test_input.txt
python main.py debug 3 1 -i real            # same by day + part, on input.txt (-i auto|tests|test|real)
python main.py debug Day3/part1.py -n ex2   # only tests whose name contains "ex2"
python main.py debug Day3/part1.py --pdb    # open pdb at the line that crashed
```

## The menu

`python main.py` with no command (it needs a TTY; otherwise it prints a hint and exits with 1).

- Home screen (`home_menu`): overview table of the days (title, puzzle texts, number of tests, input present), then pick a day, "Ny dag", "Kjør alle tester", "Hjelp og kommandoer" or "Avslutt".
- Day screen (`day_menu`): run on `input.txt` / tests / `test_input.txt` (then "which part?", and "which solution?" if a single part has several), read or paste the puzzle text, add a test, debug. Actions that can't run are shown disabled with the reason.
- Every screen starts with `header(*crumbs)`, which clears the terminal and prints the title bar with a breadcrumb trail. Actions run through `repeat()`, which offers "Kjør på nytt" afterwards and catches `typer.Exit` and Ctrl+C.
- The menu does no work of its own. It calls the same functions as the commands (`run_and_show`, `run_tests`, `run_all_tests`, `add_test_flow`, `debug_flow`, `create_day`), so a new feature should be a function that both a command and a menu entry call. Also add it to `help_screen()`.
- Menus go through `select()` (questionary with `MENU_STYLE`; returns `None` on Ctrl+C).

## Puzzle text

- `puzzle_path()` looks in `DayN/partM.md` first and falls back to the older `Story/Puzzle_dayN_partM.md`.
- `puzzle_panel()` renders it with `rich.markdown.Markdown`. A `--- Title ---` line (as pasted from the site) is turned into a heading. `day_title()` reads the puzzle name from the first line of part 1.
- `show_long()` uses a pager when the text is taller than the terminal. Screens are at most `MAX_WIDTH` columns wide.
- Tidying the markdown of a puzzle text (headings, lists, code blocks) is framework work and fine. Reasoning about its content is not.

## Debugging

- `.vscode/launch.json` has three F5 configurations that run `main.py debug ${file}`: on tests, on one test picked by name, and on `input.txt`. `.vscode/settings.json` points VS Code at `.venv`.
- In `debug`, exceptions from `solve()` are re-raised uncaught on purpose, so an attached debugger stops where the code crashed. Typer has `pretty_exceptions_show_locals=False` so tracebacks don't dump whole inputs.
- The spinner (`busy()`) is skipped when a debugger is attached. A custom `sys.breakpointhook` stops the spinner and opens pdb in the caller's frame, so `breakpoint()` also works in `run` and `test`. It is only installed if nobody (such as debugpy) has replaced the hook already, and it respects `PYTHONBREAKPOINT`.

Use the project venv: `.venv/bin/python` (Python 3.15, made with uv, no pyproject). Dependencies: `typer`, `rich`, `questionary`. `tomllib` is from the standard library.

## tests.toml format

```toml
[[test]]
name = "Eksempel 1"      # optional, defaults to "#n"
input = '''
...pasted example...
'''                      # or: file = "test_input.txt" (relative to DayN/)
part1 = 42               # optional expected answer
part2 = "abc"            # optional expected answer
parts = [2]              # optional; default = parts with an expected answer, else both
```

- An answer is compared as `str(answer).strip() == str(expected).strip()`, and `None` always fails.
- Results: ✓ passed, ✗ wrong, 💥 crashed (with a traceback), • no expected answer (the answer is shown but not checked).
- Strict validation: unknown keys, `[test]` instead of `[[test]]`, both or neither of `input`/`file`, and bad `parts` all raise `RunnerError` with a readable message.
- `add-test` writes inputs as TOML literal strings (`'''`), and falls back to an escaped `"""` string if the input contains `'''`. Integer answers are written as numbers, everything else as strings.

## Code conventions

- User-facing terminal text is in **Norwegian** (bokmål). Code, comments and docstrings are in English.
- `RunnerError` means a setup problem (missing file, no `solve`, bad `INPUT`, bad `tests.toml`) and is shown as a short red message. Any other exception comes from the user's code and is shown with a full traceback.
- Anything user-controlled that is printed through rich (answers, test names, error messages) must go through `rich.markup.escape`, because otherwise text like `[1, 2]` or `[[test]]` disappears as markup.
- Keep `README.md` in sync when commands change.
