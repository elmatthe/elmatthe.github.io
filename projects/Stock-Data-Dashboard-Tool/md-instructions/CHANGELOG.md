# Stock Comparison & Analytics Tool - Changelog

## Unreleased — 2026-12-26 (image library)
- **Desktop: Pillow 13.0.0 instead of 12.2.0.** It writes and converts the chart pictures; the newer version closes known
  security holes. A program that is already set up gets it at its next start, once, over the Internet. Figures, charts
  and exports are the same.

## Unreleased — 2026-12-25 (where periods start and end; web and desktop)
- **Website: a horizon is measured from the last close on or before its first day**, as published one-year and
  year-to-date returns are, and YTD from the last close of the year before. It began with the first close *after* that
  day, so every total missed one session's return. Totals move by that one session, usually by less than 2%. The dates used are shown as before. Six months of complete prices are no longer
  marked as "less than six months" (three runs in four were).
- **Desktop: a week or month that the end date cuts short is left out.** A run to Wednesday 2024-03-13 counted that
  day's price as March's, which turned a total return of -1.11% into +1.73%. The log names what is left out. A file
  that itself ends inside a month is treated the same way; files of weekly or monthly prices keep their last one. The
  12-month charts of a daily run use completed months only.
- Desktop: **rolling volatility** uses each ticker's own last 26 weekly or 12 monthly returns. When two markets' weeks
  end on different days, half the window was empty.
- **A price that grows at a constant rate has no Sharpe ratio.** Its returns differ by rounding only, which gave 4 x 10^13.
  The website no longer says that such a price "did not change".
- Desktop: a period without a completed week or month (such as the current month) says so; it ended with "single
  positional indexer is out-of-bounds". One price only, and so no return, is said too. The sample in `test-files/` needs
  the Daily frequency: the README, the window and the messages name it.
- Desktop: a UTF-16 file without a byte-order mark, and a file that another program has locked, are named with what to do.
- **Keys and settings:** a `keys.json` that cannot be read was replaced without a word by the next key you saved. It is
  reported at the start and kept beside the new file. A plan limit of 0.5, or a damaged one, no longer stops every
  request.
- An answer that is cut off, names another symbol, holds an impossible date or number or cannot be read for any other
  reason is a failure of that source, and the next one is asked. Marketstack's rows without a price are left out. "Check
  again" clears a limit only after a good answer.

## Unreleased — 2026-12-25 (setup and launcher)
- **Setup repairs any damaged package.** Only the packages named in `requirements.txt` were checked, by importing
  them. The files of every installed package are now compared with its own list, all packages have a fixed version,
  and the environment is built again when reinstalling is not enough; the old one returns if that fails.
- **Starts from a network folder** (`\\server\share`), which failed before with a wrong message.
- A folder path that is too long, an incomplete copy (a program started inside the ZIP), a read-only folder and
  characters that Python cannot use in a path are named, with what to do.
- The program's own exit code is passed on, and the log is mentioned only when this start wrote one.

## Unreleased — 2026-12-25 (annualized figures and prices; web and desktop)
- **Annualized figures need a price for every period.** Every return counted as one trading day,
  week or month, whatever its length: a year with a six-month hole was annualized at 23.96%
  instead of 11.20%, and three adjusted closes in 210 rows at 9,812,898%. A series with more holes
  than holidays explain now has no annualized return, volatility, Sharpe ratio or annualized alpha
  (on the desktop also no rolling volatility), with the reason and dates; one gap leaves them
  approximate. Total return, drawdown, correlation, beta and every figure of a complete series are
  unchanged.
- **One kind of price per series.** Prices without the chosen kind (adjusted or plain) are left out
  with their number and dates. Two offline files of one ticker, one without adjusted closes, are no
  longer mixed (+106% in one case), and an adjusted close is never shown as a plain one.
- **An unfinished day is not a close.** The price of a session that was still trading when the
  source was asked became its close after midnight. The time of the request decides now, with the
  exchange's closing time. Alpha Vantage, Marketstack and Alpaca gave the running price at once.
- Website: 1D compares the two latest sessions only; a price from months ago was compared as
  today's return. One security left out no longer ends the comparison with "Unexpected error". A
  split needs evidence: ordinary weekly and monthly moves, and closes already adjusted for splits,
  no longer exclude a security.
- Website: imported prices follow the desktop's rules. `"12,50"` was read as 1250; it is refused
  with its line. A row with more cells than the header is refused.
- Desktop: "Data Completeness" sees gaps inside offline files and allows for each exchange's own
  closures. One return is not annualized. A decimal comma without quotes that fills the next column
  (12 | 50) is recognised in files with three prices or more.
- Marketstack: a unit that changes within a series is refused; a currency the source does not state
  stays unknown.
- Website: CSV exports start no formula when the file is split at commas, semicolons, tabs or line
  breaks, as on the desktop.

## Unreleased — 2026-12-25 (CSV export)
- The CSV files are also safe to open with another separator. Text was checked at its first
  character only, but a spreadsheet that separates at `;` (the list separator in much of Europe)
  or at tabs starts a new cell inside a text, a line break inside a text can start a new row, and
  Excel's text import then separates at the commas inside a text as well: a ticker such as
  `X;=1+1` became a live formula. Every place in a text where a formula could start now gets an
  apostrophe, in the data, row labels, headers, warnings and settings. Other text (`Close; 5 gaps`),
  numbers and dates, and the Excel workbook, are written exactly as before.

## Unreleased — 2026-12-24 (data integrity)
- **A past or long period is no longer cut short in silence.** The range asked for was chosen
  from the length of the period, but Yahoo Finance's ranges count back from today: calendar 2024,
  requested in November 2026, came back as 27 of its 262 sessions and was marked "Complete". The
  range now reaches the start date, the prices returned are checked against the dates selected,
  a source that covers only part is followed by the next one in your list, and what is still
  missing is named in the log, in Data Completeness and in the exported Settings
  (`dates_covered`). Alpha Vantage's latest 100 sessions are used only when they reach the start.
- **Offline CSV files are read as written or refused** with file, line, value and reason. Before,
  day-first dates were guessed from the first row (most rows then dropped or put on a wrong day),
  prices such as "1,234.56" or text vanished, and a file without a Date header was dated 1970.
  Month-first dates (`01/31/2024`), which happened to be read correctly, are refused too: nothing
  in a file tells them from day-first dates. Use `YYYY-MM-DD`.
- Exchange rates of 0, below 0 or not finite in `fx_rates.csv` stop the run (they gave a maximum
  drawdown or total return of -100%). Total return and drawdown use the same prices as volatility.
- Pence and pound rows in one ticker are converted row by row (upper-casing had made both "GBP",
  a false 99% loss). Two currencies in one ticker are refused, as on the website; before, the most
  common one was used with a warning. A row without a currency beside pence or pounds is refused,
  because its unit is unknown; a row without a ticker is refused instead of being set aside.
- Months without an adjusted close, and prices dropped for want of an exchange rate, are no longer
  marked "Complete".
- Exports: text that a spreadsheet would run as a formula is neutralised again in every table,
  row label and header (the check looked for a column type that pandas 3 no longer uses).
- Provider keys are never sent on when a provider redirects to another address, directly or in steps.
- An empty or mistyped start or end date, and a start after the end, get a plain message.
- Tests: annualization factors (252, 52, 12), independent references for every case above.

## v0.6.0 — 2026-11-04 (candidate; not released)
- Financial parity with the browser tool (2026-11-23): correlation, beta, regression, their
  scatter plots and the rolling correlation now pair returns only over identical intervals
  (`compute_interval_returns`), so a two-day return across one exchange's holiday is no longer
  paired with another exchange's one-day return ending the same day; weekly and monthly returns
  pair by ISO week and month. Pairs sharing fewer than 3 intervals are left blank and named in
  the log. Historical exchange rates fall back to the European Central Bank when the Bank of
  Canada cannot answer or does not publish a currency (one source per comparison, as in the
  browser); the log and the Excel Settings sheet name each currency's rate source. In Log
  returns mode, Sharpe and alpha subtract ln(1 + risk-free rate) per period instead of the
  simple rate (Sharpe was understated by up to 0.18 at a 25% rate); the regression summary
  says alpha is per period.
- After independent review: Windows now gets a time-zone database (`tzdata`), without which
  every exchange's date silently fell back to UTC there. Prices from before a listing date are
  removed where every history source is read, before resampling. The source order in the
  export is the one at the start of the run. A pause Yahoo Finance asks for longer than two
  hours is honoured (up to 24 hours at a time), not cut short.
- Financial verification: Bank of Canada rates are now requested from 14 days before the
  window (as in the browser tool), so a first price on a day without a fixing (Canada Day,
  for example) is converted with the latest earlier fixing instead of being dropped. Offline
  CSV prices in `ZAc` (rand cents) and `ILA` (agorot) are now converted to ZAR and ILS, as
  v0.4.1 intended; before, only pence were. Metrics, correlation and regression are checked
  against hand arithmetic and numpy/scipy, and against the browser engine on one fixture.
- Data source "Market data (your source list)" replaces the single provider choice: Yahoo
  Finance through the site's data gateway (no key; first by default), then Alpha Vantage,
  Marketstack and Alpaca with your own keys, in the order you set under "Sources…" (Move
  up / Move down, Alt+Up / Alt+Down, drag; on/off). Finnhub gives latest prices only and is
  shown but never asked for history.
- Each ticker uses the first source that can give its history; a source whose series would
  be coarser than the analysis frequency (Alpha Vantage's weekly closes for a Daily
  analysis) is skipped with the reason. Logs and the Settings sheet of the Excel export
  record the source order and each series' source, with the sources tried or skipped.
- Yahoo Finance requests go one at a time, are reused for 12 hours (history), and pause
  after any "slow down" answer. Offline CSV mode is unchanged.

## v0.4.1 - 2026-11-02
- Fixed London (pence) listings: yfinance reports them as `GBp`, which was upper-cased to `GBP`
  without dividing by 100, so price levels, charts, exports and FX-normalized levels were 100x
  too large (returns and correlations were unaffected). Yahoo and offline-CSV prices quoted in
  `GBp`/`GBX` (also `ZAc`, `ILA`) are now converted to the major currency with a warning.
- When Yahoo reports no currency at all, a London (`.L`) listing is no longer assumed to be in
  GBP (it may be pence, pounds or USD); other suffix guesses are reported as warnings.
- Web tool (same release): price data comes from your own CSV files or your own free Alpha
  Vantage key (no public relays); normalization uses Bank of Canada rates (ECB fallback); weekly
  and monthly data are supported; the price basis (adjusted vs close) is shown everywhere.

## v0.4.0 - 2026-09-28
- Replaced `setup_and_run.bat/.command` with the standard one-click launchers
  `Setup_and_Run-stock-data-dashboard-tool.bat/.command` and `scripts/bootstrap.py`: a
  repo-root `.venv` is proven (exact pins, imports, `pip check`) before each launch and
  repaired only when needed; healthy launches no longer reinstall packages. Python 3.11-3.14
  is found first (never the Microsoft Store alias) and installed per user only with consent.
- Yahoo Finance is now the only online data source: removed the unused Alpha Vantage,
  Twelve Data and Polygon provider stubs, the API-key config loader and
  `files/config.example.json`.
- Bumped `yfinance` 1.3.0 -> 1.7.0 (verified live for US, `.TO`, `.L` pence and `=X` FX).
- Moved tests to `files/tests/`; `pytest` is no longer installed into the user environment.
- Removed developer workspace notes from the distributed folder; the user ZIP now contains
  only the launchers, `scripts/`, `config.toml`, README and the offline sample data.

## v0.3.0 - 2026-06-29
- Added user-selectable **Currency Normalization** ("Normalize to currency": Off / USD / CAD / EUR / GBP) in both the desktop app and the in-browser web dashboard, with identical behavior, labels, and an Off default.
- Prices are now converted into one common currency **before** any returns, total/annualized return, volatility, Sharpe, drawdown, indexed price, cumulative return, correlation, or regression are computed, so cross-currency comparisons reflect true performance instead of USD/CAD FX drift.
- FX rates are pulled from the existing Yahoo Finance path as `<native><target>=X` pairs (e.g. `CADUSD=X`), forward-filled and aligned to each security's price dates. Conversion fails soft: an unavailable pair leaves that security in its native currency with a clear message instead of crashing.
- When normalization is active, the currency note changes to confirm the active mode (e.g. "FX normalization ON - all series converted to USD using daily Yahoo Finance FX rates"); when Off, the existing multi-currency warning is kept.
- Offline Sample mode demonstrates normalization using a small bundled FX rate file (`test-files/fx_rates.csv`; the web dashboard embeds the same rates), so the feature works offline without a network call.
- Reused the existing data layer for FX; no new third-party dependency was added (Yahoo via `yfinance` desktop, public proxy on web).
- Added pytest regression tests for FX conversion (`tests/test_fx_normalization.py`): known prices + known FX rate assert converted metrics, forward/back-fill alignment, no-op when already in target currency, fail-soft on missing rates, and the bundled offline FX loader/inverse derivation.
- Bug pass: investigated the INTC USD vs INTC.TO/INTC.NE divergence and the implausible short-window annualized figures. Findings recorded in `handoff.md`; the cross-currency portion is resolved by normalization, and the common-window/short-window annualization items are flagged there for review rather than silently changed.

## v0.2.5 - 2026-06-09
- Fixed Regression Analysis dropdown so selected regression details and scatterplot update correctly.
- Improved rolling volatility and rolling correlation chart calculations for cleaner visuals.
- Added exported JPG visualization folder alongside Excel and CSV exports.
- Corrected fresh-launch default frequency to Monthly.
- Hid Offline CSV sample-date helper text unless Offline CSV mode is selected.
- Added minimal ZIP release guidance.

## v0.2.4 - 2026-06-09
- Improved Offline CSV date-range mismatch messaging.
- Added clearer guidance when sample CSV data exists but does not overlap the selected date range.
- Reduced confusion from generic not-enough-data popups in Offline CSV mode.
- Added guidance to use the sample CSV date range or switch to Yahoo Finance for live market data.
- Kept FX conversion, Alpha Vantage, and Twelve Data as future enhancements.

## v0.2.3 - 2026-06-09
- Added user-selected currency mismatch warnings when a ticker's selected currency differs from the detected data-source currency.
- Added Offline CSV currency detection from CSV Currency columns.
- Kept analysis non-blocking when currency mismatches are detected.

## v0.2.1 - 2026-06-09
- Removed saved comparison profile functionality because the app is intended as a one-time analysis/export tool.
- Removed Save Profile and Load Profile buttons from the GUI.
- Removed profile folder/config/test references.
- Improved Offline CSV loading for combined CSV and one-file-per-ticker formats.
- Added clearer Offline CSV warnings for missing tickers, invalid folders, missing columns, missing price columns, and date ranges with no overlap.
- Reduced repetitive ticker failure popups in Offline CSV mode.
- Updated documentation to explain Offline CSV testing and expected CSV formats.

## v0.2.0 - 2026-06-09
- Added user-selectable export folder.
- Added GUI chart viewing instead of plot paths only.
- Added risk/return scatterplot.
- Added drawdown chart.
- Added rolling volatility chart.
- Added chart insertion into Excel exports.
- Added website asset output folder for future GitHub Pages visuals.
- Added diversification summary.
- Improved regression selection display and scatterplot selection support.
- Added tests for new plot/export/config behaviour.

## v0.1.0 - 2026-06-09
- Initial project scaffold created.
- Added cross-platform setup launchers.
- Added Tkinter GUI for ticker entry, analysis controls, results tabs, exports, and warnings.
- Added analytics, data source, plotting, export, and config module structure.
- Implemented dashboard metrics, return calculations, correlation matrix, regression analytics, and diversification flags.
- Implemented Offline CSV mode and Yahoo Finance mode.
- Added Matplotlib plot generation and Excel/CSV exports.
- Added pinned dependencies and pytest coverage for analytics, offline CSV, and exports.
