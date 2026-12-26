# Monte Carlo Retirement Simulator — Changelog

## Unreleased — 2026-12-26 (edge cases of the results; web and desktop, engine 2.0.1)
- **100% means that no path failed.** One failed path of 10,000 was shown as "100.0%" on the page, in the result
  line and in the workbook. They show 99.99% now: two decimals where one would read as 100% or 0%.
- **Whether anything is left is decided exactly.** A plan that ends at exactly $0 fails, as documented. Rounding left
  $0.00000000000003 in 15 of 100 such plans without volatility, which then counted as 100% success. Whatever is above
  $0 is not ruin, at any size: $500 left after a withdrawal of a trillion counts. In plans that spend a return above
  30% for decades, rounding grew until it decided: some were ruined and some ended with billions although their
  balance never changes.
- An amount with more digits than a number holds (999999999999999.99) counts, and is listed in the exports, as typed.
- **No withdrawal rate when the median at retirement is $0**: n/a instead of 0.00%. A rate that rounds to 0.00% is
  shown as below 0.01%.
- Desktop: no report was written ("float division by zero") when inflation near -100% over many years made today's
  dollars too large for a number. Those values are n/a, as on the page.
- "Years to retirement" with many digits froze the window or the page while today's dollars were converted. The
  conversion is shown for inputs that a run accepts.
- Every other result is unchanged (400 seeded runs with 112,950 paths: identical in both apps).

## Unreleased — 2026-12-25 (setup and launcher)
- **Setup repairs any damaged package.** Only the packages named in `requirements.txt` were checked, by importing
  them. The files of every installed package are now compared with its own list, all packages have a fixed version,
  and the environment is built again when reinstalling is not enough; the old one returns if that fails.
- **Starts from a network folder** (`\\server\share`), which failed before with a wrong message.
- A folder path that is too long, an incomplete copy (a program started inside the ZIP), a read-only folder and
  characters that Python cannot use in a path are named, with what to do.
- The program's own exit code is passed on, and the log is mentioned only when this start wrote one.

## Unreleased — 2026-11-23 (PR 46 application fixes)
- Run Simulation with an unreadable target workbook (a folder named `.xlsx`, a workbook locked by Excel, no read
  access) now shows an error and changes nothing; before, the error was raised inside the Tk callback and the
  button silently did nothing.
- CSV numbers are now written exactly as the web app writes them (JavaScript `String(number)`): values above
  2^53, between 1e-6 and 1e-4, and exponents had different text (the parsed numbers were always equal).
- Tests: an independent reimplementation of the model and generator (20 seeded scenarios, both engines), a
  five-path case calculated by hand, a scipy-integrated failure probability, and Excel/CSV read-back.

## v1.2.0 — 2026-11-03
- Spending basis: spending and pension can be entered in first-retirement-year dollars (the
  default, unchanged) or in today's dollars, converted with (spending - pension) x
  (1 + inflation)^years to retirement. The converted first-year withdrawal is shown and exported.
- Reproducible runs: a random-seed field and a port of the web app's generator (mulberry32 +
  Box-Muller, `monte_carlo/rng.py`); the same seed and inputs give the same failed-path count and
  percentiles as the web app (within about 1e-15). The seed, generator, engine version and model
  are written to the Excel report and the CSV. Replaces NumPy's unseeded legacy generator.
- Same text parsing, validation messages and assumption warnings as the web app (extreme or
  impossible volatility, 0.07 typed for 7%, inflation of -100%); warnings stay shown after a run.
- "Safe Withdrawal Rate" renamed "Initial withdrawal rate"; the report adds today's-dollar
  percentiles; the CSV now uses the web app's layout (inputs, seed, model, warnings, nominal
  and real percentiles).
- Existing workbooks: if a workbook has pictures, shapes, charts, pivot tables or form controls
  that openpyxl cannot keep, the program offers to save a new workbook instead of changing it.
- Load Sample Scenario can no longer produce pension income >= spending.
- Resizable two-column window with sharp text at Windows display scaling.

## v1.1.0 — 2026-09-28
- Replaced `setup_and_run.bat/.command` with the standard one-click launchers
  `Setup_and_Run-monte-carlo-retirement-simulator.bat/.command` and `scripts/bootstrap.py`: a repo-root `.venv` is
  proven (exact pins, imports, `pip check`) before each launch and repaired only when needed;
  healthy launches no longer reinstall packages. Python 3.11-3.14 is found first (never the
  Microsoft Store alias) and installed per user only with consent (no all-users option).
- Web simulator: extracted to `assets/js/monte-carlo/`, now enforces the same validation as
  `core.py` (including pension income below spending) and the same 10,000-simulation limit;
  added CSV export and an accessible checkpoint table. Parity with `core.py` is tested.
- Moved tests to `files/tests/`; `pytest` is no longer installed into the user environment.

## v1.0.1 — Mon 06/15/2026
- Fixed the Windows launcher: `setup_and_run.bat` failed at `Checking for Python...`
  with `: was unexpected at this time.` Literal parentheses inside parenthesized
  `if (...)` blocks were parsed by cmd as command groups; replaced/removed them so the
  block parses correctly. Also replaced security-prompt-bypass wording with neutral
  guidance in the launchers and README.
- Fixed dependency install on current Python versions: bumped `numpy` `2.1.3` -> `2.4.6`
  and `matplotlib` `3.9.2` -> `3.10.9`. The older pins had no prebuilt wheels for newer
  Python, so pip tried to compile numpy from source and failed (no C compiler / Visual
  Studio). The new versions ship wheels (same stack the Stock Data Dashboard uses).
- Added a "Load Sample Scenario" button to the desktop app, matching the web simulator.
  Both now fill the inputs with randomized-but-plausible values on each click instead of
  one fixed scenario.

## v1.0.0 — Mon 06/08/2026
- Restructured the simulator into a clean, downloadable repo
  (`monte-carlo-retirement-simulator`) matching the Portfolio Rebalancer tool, with a minimal
  root: `README.md`, `setup_and_run.bat`, `setup_and_run.command`, plus `md-instructions/`
  and `scripts/` folders.
- Split the original single-file `monte_carlo_simulator.py` into focused modules under
  `scripts/monte_carlo/`:
  - `models.py` — data models, `ValidationError`, and shared constants
  - `deps.py` — guarded optional imports (numpy/openpyxl/matplotlib) + dependency checks
  - `core.py` — the simulation engine and input validation (numpy only; testable in isolation)
  - `export.py` — Excel report (summary/percentiles/chart) and CSV export
  - `ui.py` — the tkinter window
  - `main.py` — entry point
- Added cross-platform setup launchers: install Python only if missing, build a local
  `.venv`, install pinned dependencies, and run the tool. The same file re-launches the tool
  on later runs.
- Pinned all dependencies in `scripts/requirements.txt` (`numpy==2.1.3`, `openpyxl==3.1.5`,
  `matplotlib==3.9.2`, `pytest==8.3.4`).
- Added a `pytest` suite covering result shape, percentile ordering, success-probability
  bounds, seeded determinism, and the validation rules.
- Wrote a non-technical README covering the tools used, download from the website/GitHub,
  setup, and usage.
- Website: the project-page download button now serves
  `monte-carlo-retirement-simulator.zip` (a zip of this folder) instead of a single `.py`
  file.

### Inherited from the previous Monte_Carlo_Simulator build
- Two-phase (accumulation + decumulation) annual Monte Carlo model with normal return draws.
- Probability of success, percentile bands, median ruin year, and safe withdrawal rate.
- Formatted Excel report with summary, percentiles, and an embedded fan chart, plus optional
  CSV export.
- Threaded execution with a live status bar and full input validation / overflow safety.
