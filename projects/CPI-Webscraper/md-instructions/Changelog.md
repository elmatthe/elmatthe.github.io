# CPI-Webscraper — Changelog

## Unreleased — 2026-12-26 (configuration example)
- `config.example.toml` is the tracked example, with a blank key; `config.toml`, which holds your key, is no longer
  tracked. The program works as before and the download is unchanged. A clone in which a key was saved needs one manual
  step at the next pull (Decisions #014).

## Unreleased — 2026-12-25 (setup, launcher and one message)
- **A damaged environment is always repaired.** Setup now looks at the files of every installed package, also those only
  another package needs, and builds `.venv` again when reinstalling is not enough (pip refuses to replace a package
  whose file list is gone; that failed on every start). The old `.venv` is deleted only when the new one works.
- **A first start from a network folder works.** pip cannot install from a temporary folder on `\\server\share`.
- When the installer fails, its own last lines are shown; it runs without a window, so its reason was lost. A folder
  path too long for Windows and an incomplete copy are named, before anything is downloaded where that is certain.
- The launcher prints no red "py is not recognized" text on PCs without the `py` command, asks for the whole ZIP when it
  runs without its folder, and passes the program's own exit code on, also after a crash.
- The launcher and the request header said 0.3.0. The version is stated once, in `cpi_config.py`.
- The download no longer installs pytest, and its README names only files that are in it.
- A single month before 1913 is moved to January 1913; the note no longer calls that "the current month".

## Unreleased — 2026-12-25 (a missing last day)
- **A value of the next month no longer makes an earlier day the month's end.** With 3.80 for 30 October, nothing for
  31 October and 3.90 for 1 November, October was written as 3.80. M/N/O now need a value for the last day itself
  (every calendar day for DFF, weekdays for the other two). Otherwise the cell stays blank, a stored value is kept,
  and the completion message names the column and the month, apart from months that are only not published yet.
- The one exception is a last weekday that is a US market holiday. Only Good Friday and Memorial Day can be: the trading
  day before counts once a later value exists, as before.
- A download of one old month whose last day is missing is not refused as an empty answer.
- In FRED's full histories (1,595 month ends to November 2026) nothing changes: the only last weekdays without a value
  are those two holidays.

## Unreleased — 2026-12-25 (month-end values)
- **A month that has just ended no longer gets a provisional month-end value.** FRED publishes DFF on the next
  business day and SP500 and T10Y2Y in the evening, but the program took the last value it could get as soon as the
  PC's calendar showed a new month: October 2026 downloaded on Monday 2 November had Thursday's DFF. M/N/O now stay
  blank until FRED has a value for the month's last day (every calendar day for DFF, weekdays for the other two) or
  for a later one, and the completion message names what is still missing. A number of days passing is never enough.
- To see that, the three daily series are requested ten days past the last month; those days never become values.
- The current month and date are New York's instead of the PC's: in Tokyo on the morning of 1 December, New York had
  not closed on 30 November. The same date is used from the click to the workbook.
- The merge is unchanged: a stored value is kept when the download has none for it.
- **A year or more left out by a source is named.** An answer can be well formed and still lack ten years of a series;
  those cells stayed blank without a word. The completion message now names the column and the months.

## Unreleased — 2026-12-24 (merge data integrity)
- **Merging no longer erases stored values.** A cell the download has no value for keeps the stored value; before,
  the whole row was replaced, so re-downloading months older than FRED's ten-year window erased their S&P 500
  values for good. Downloaded values (zero included) still replace. The end-of-month columns of the unfinished
  month are still cleared. The completion message reports how many stored values were kept.
- Months are matched by year and month: a stored row dated 2023-12-31 is updated instead of gaining a second row
  for December 2023. Two stored rows for one month stop the write and are both named.
- Columns are matched by the sheet's header row: after a column-order change in `config.toml`, stored rows move
  with their headers instead of ending up under the wrong ones. Unknown or ambiguous headers, and a column with
  values but no header, stop the write. Workbooks from v0.2.0 (17 columns) merge: their two missing series start empty.
- `config.toml` headers that could mean two series are refused before the first write, not by the next merge.
- Merged cells are also refused where added months would be written, not only within the rows already used.
- A stored Excel error (`#N/A`, ...) that would have been written back as the number -2146826246 stops the write.
- The download and the merge use one "today", so a run that crosses midnight at a month end cannot disagree about
  the unfinished month.
- This repository now holds the website's published v0.4.0 source; its own `files/CPI.xlsx` is unchanged.

## Unreleased — 2026-12-25 (text in the raw sheet)
- **Stored text no longer turns into a formula.** A merge writes the kept cells back, and Excel read text such as
  `=1+1` as if it had been typed: it became a live formula. Text such as `2024`, `3.10`, `1/2`, `TRUE` or `#N/A`
  became a number, a date, a logical value or an error, and text starting with an apostrophe lost it. Kept text is
  now written back as exactly the same text.
- The same for headers from `config.toml`, in a merge and with "Replace all rows": a header such as `2024` stays
  text, so the next merge recognises it instead of refusing it. A header that starts with `=`, `+`, `-` or `@` is
  still refused, now by name.
- Before saving, the raw area is read back from Excel; a difference stops the write with the header and month, and
  the file is unchanged. Text longer than 32,766 characters is refused with its cell before anything is cleared.

## Unreleased — 2026-11-23 (PR 46 application fixes)
- Public `files/CPI.xlsx`: chart caches are now kept empty (format code and point count, no values) instead of
  removed. Removing them made Excel drop chart 1's legend customizations (a hidden entry and a formatted entry)
  the first time the workbook was saved, with or without a download. Regenerated from the canonical workbook;
  still no S&P 500 values or cached results (`_tools/cpi_public_workbook.py --check`).
- Excel refusing the automation (RPC_E_CALL_REJECTED: busy, or a prompt such as Microsoft 365's "Powering your
  experiences" notice) now ends with a clear message and the file unchanged, instead of a raw COM error; a
  private Excel instance that refuses to close is ended instead of being left hidden. A failure while closing
  Excel no longer reports a completed save as failed.
- The opt-in real-Excel regression now checks the actual preservation contract (formulas, effective formatting,
  structure, names, chart definitions, raw values outside the written months, and model results when the source
  is already calculated) instead of byte-level cached values, which the public copy cannot have. It can also run
  on a private workbook (`CPI_EXCEL_WORKBOOK`). Passes on the public copy and the canonical workbook.
- README: reopening in Excel recalculates the model (verified with real Excel).
- Source validation now uses the same "today" as the range clamp and the unfinished-month blanking, so a
  download crossing midnight at a month end cannot validate against a different month.
- Tests: an independent table of the 19 columns' official series IDs, and a hand-computed CSV (end-of-month
  reduction with weekends, holidays, a leap day and a missing last day; blank gaps; current month) that the
  desktop and web engines must both reproduce byte for byte.

## v0.4.0 — 2026-11-03 (website copy)
- Public `files/CPI.xlsx`: removed the 121 S&P 500 values (column N) and every saved formula, spill and chart
  result (they could be derived from them; Excel recalculates on first open), the local absolute path, the Office
  add-in reference, printer settings and author names (`_tools/cpi_public_workbook.py`). Formulas, charts, styles
  and sheets are unchanged.
- Downloads are merged into the raw sheet (other months are kept); "Replace all rows" restores the old behaviour
  after a confirmation. Rows without a valid date or with a repeated month stop the write.
- End month clamped to the current month; invalid months rejected with a clear message. The current month's
  end-of-month values (DFF, SP500, T10Y2Y) are left blank until the month ends.
- HTTP 4xx other than 409/429 are not retried; distinct messages for a rejected FRED key, Statistics Canada's
  update window (409) and rate limits (429).
- Downloads run on a worker thread with progress and Cancel; the FRED key is saved only when "Remember on this
  computer" is ticked; clickable key link; Statistics Canada Open Licence and FRED notices in the window.
- Removed the undocumented OneDrive /pause and /resume calls and the 2 s sleep.
- The optional Yahoo Finance S&P 500 backfill is no longer offered (`add_missing_data = true` stops with an
  explanation); its isolated code and tests remain pending an owner decision.
- After a download the window tells the user to recalculate in Excel (Ctrl+Alt+F9); see README.

## 0.3.0 final audit — approved checkpoint — 2026-09-15

- Independently verified the user's corrected recession indicators (1,364 published months, zero mismatches) and FRED-only canonical S&P data (121 months, exact equality).
- Audited the latest chart date controls/helper relocation and accepted AF/AG formatting; 6,078 helper dates/values matched the model independently.
- Corrected the regression's handling of empty array-interior XML markers and strengthened cached-value comparison; added tests that still reject real formula/value changes.
- Included the user-supplied optional Office Script; reviewed its API calls and passed four mocked execution scenarios.
- User explicitly approved retaining the annotation in US Data BC1358, superseding the earlier blank-cell requirement. Finalized the exact approved workbook regression hash and removed the obsolete manual correction report.
- Approved the final release-candidate audit and normal feature-to-main integration. No runtime feature changes, tag or GitHub Release in this audit.

## 0.3.0 follow-up — 2026-09-15 — Release candidate

- Adopted the user's corrected canonical workbook and final A–S schema: A–O unchanged, P/Q Treasury averages, R/S headline/core PCE. Audited model references; no workbook bytes were changed by implementation.
- Replaced positional source-definition zips with explicit stable-ID mappings and synchronized order-sensitive config/tests/verify/docs.
- Added strict, backward-compatible default-off `sp500_history.add_missing_data`; safely appended it to private root config without exposing/changing the key or existing settings.
- Added optional unofficial Yahoo ^GSPC raw daily-Close history through direct requests to chart JSON, exchange-timezone parsing, FRED-first precedence and bounded overlap validation. No yfinance/pandas, adjusted-close, CSV/crumb or additional credential/dependency.
- Live endpoint initially returned 429 without an identifying User-Agent; explicit period bounds plus CPI-Webscraper/0.3.0 returned daily history from 1927-12-30. All 120 completed overlap months agreed within 0.000234375 points; adopted a 0.005-point absolute tolerance. Implemented TRUE merge passed live at the moving FRED boundary.
- Added offline parser/config/merge/atomicity coverage and updated the canonical schema/hash regression without weakening model-preservation checks.
- Audited every populated US Data AD month against USREC: 38 manual corrections listed with exact cells; 1,326 other months agree. Workbook correction and visual acceptance remain manual gates.

## 0.3.0 — 2026-09-14 — Release candidate

- Established stable `scripts/cpi_webscraper.py` entry point and focused config, source, workbook and bootstrap modules; retained the simple tkinter workflow and added the FRED notice.
- Added private root TOML configuration, blank-key template, strict complete-ID validation, editable sheet/headers/order, safe legacy migration and comment-preserving key persistence.
- Replaced the previous Fed Funds target-bound source with DFF effective-rate EOP; appended GS10/GS2 monthly Treasury averages at R/S. Kept A–Q roles, first-of-month keys, all five StatCan vectors and exact S&P semantics.
- Fixed overlapping StatCan chunks; enforce bounded HTTP retries, sanitized errors, response/schema validation and complete collection before Excel access. Verified all 17 government/economic historical starts live; S&P was not requested because organizational permission is a manual gate.
- Replaced row deletion/openpyxl production writing with pywin32 Excel COM ClearContents and bulk assignment. Suppressed session recalculation after real regression exposed dynamic-array spill/format changes. The corrected disposable-copy regression passes and the canonical workbook remains unchanged.
- Rebuilt setup around runtime assessment, venv repair, exact dependency reconciliation, import proof and config validation. Healthy repeat launches avoid pip. Updated requests to 2.34.2 and added pywin32 312; retained other exact pins.
- Expanded offline config/source/COM/bootstrap tests and added opt-in canonical workbook and live-source checks. Strengthened offline verify for pins/imports, schema, secrets, obsolete names and shipped structure.
- Consolidated permanent docs and ignored local config, runtime/test scratch and developer clutter. No merge/tag/release; manual launcher/Excel/S&P/independent review gates remain.

## 0.2.2 — 2026-06-19

Moved tests beneath `files/tests`, updated verification discovery and ignored pytest cache. Six baseline tests passed in the original environment.

## 0.2.1 — 2026-06-19

Pinned dependencies and pytest, introduced six offline tests and a verification script, improved user-scope setup and ignored personal FRED credential notes.

## 0.2.0 / 0.1.7 — 2026-06-18

Verified and introduced FRED API-key persistence in ignored legacy `files/config.json`.

## 0.1.6 — 2026-06-18

Initial single-script downloader: StatCan/FRED, date modes, seventeen output columns, optional CSV, openpyxl writes and best-effort OneDrive handling. Dates before January 1913 were clamped.
