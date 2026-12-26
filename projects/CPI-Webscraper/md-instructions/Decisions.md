# CPI-Webscraper — Decisions

## 014 — The template is tracked, the local configuration is not — 2026-12-26 — Claude Code

**Status:** Accepted, qualified pass (planning's review of P04-A, 2026-12-26). Added in P04-B and awaiting review: that `verify.py` knows a key by its form, and how to save a key that is only staged.

- **`config.example.toml`** (root, tracked) shows every setting with a blank key. **`config.toml`** (root) is ignored by Git, holds the key and is no longer tracked. The blank file that `elmatthe/CPI-Webscraper` tracked by mistake since 2026-09-15 stays in its history; no revision of it held a key.
- **`scripts/config-default.toml` stays.** The program makes `config.toml` from it, recognises a sheet's columns by its headers, setup looks for it, and the download contains it. Using the example instead would change program files and the download without any gain. `verify.py` and a test fail when the two differ in a setting or the example holds a key. `verify.py` looks at the files as they are and as they are staged: a key that was added and then blanked only in the file would still be committed. It knows a key by its form too (32 small letters and digits, in any file): a new clone, in which a release is checked, holds none to compare with, and the check passed there without having looked for anything.
- **The example is not a copy of the text.** Git takes two equal files for a rename. In a clone that still tracks `config.toml`, the steps Git itself suggests (`git stash`, `git pull`, `git stash pop`) then moved a saved key into the tracked example without a word. Written with one block for each column, the same steps end in a conflict and the key stays in `config.toml`. A test keeps it that way.
- **Updating a clone from before this change.** If `config.toml` was never edited, `git pull` removes the blank file and the next start makes it again. With a saved key or other headers, Git refuses the pull and changes nothing. Then: copy `config.toml` to a folder outside the repository, `git checkout HEAD -- config.toml` (this also takes it back out of the next commit if it was added), `git pull`, copy it back. If the key is only in what was added (`git diff --cached config.toml` shows it, the file does not), save that version first: `git show :config.toml > <a file outside the repository>`. If a commit of your own already has the key in it, do not push that commit: take the key out of it first, or replace the key at FRED. After a `git stash pop` that ended in a conflict, `git rm --cached config.toml` settles it; the file stays.
- **Going back to an older revision overwrites `config.toml` without asking.** Git treats ignored files as replaceable, and older revisions contain one. This is so for `git checkout` and for pulling a revert of this change. Keep a copy first, or use `git checkout --no-overwrite-ignore`. A revert should leave the file untracked: `git rm --cached config.toml` before its commit.

All of this was tried in disposable clones with a placeholder key.

## 013 — Setup repairs by reinstalling, then by building again — 2026-12-25 — Claude Code

**Status:** Accepted, qualified pass (planning's review of P03, 2026-12-26: CPI-05, DSK-04, 05, 06, 08, and what DSK-01 to 03 and 09 have in common with this launcher).

- **Order.** Install, reinstall everything, build a new `.venv`. The last step cures any damage inside `.venv`; it is not the first because it downloads everything. The old environment stays until the new one is proven, so a rebuild without an internet connection costs nothing.
- **Packages that only others need are not pinned here,** unlike in the website's three other tools. One of them is `certifi`, the list of certificate authorities: a pinned one would age until requests to FRED and Statistics Canada fail. Their files are checked all the same.
- **Folder path.** 259 characters less the longest file setup creates (107). A longer path is not refused as such: with long paths enabled this tool runs at 230. It is named when setup fails there.
- **Root `config.toml` is tracked here,** although the README, `.gitignore` and `scripts/verify.py` say it must not be: it was uploaded by hand on 2026-09-15, equal to the template, with a blank key; no revision holds a key. `verify.py` keeps failing for it, now once and by name. It was not untracked in this change: a copy of the repository with a key saved in that file would lose it, or stop, on the next pull. (Done in #014.)

## 012 — A later value does not stand in for the last day — 2026-12-25 — Claude Code

Corrects #010, which accepted a value "for any later day" as proof that the month's end was known. It proves only that the source has moved on. The last day can be missing for three reasons: it is not published yet, the source lacks it, or the market was closed.

- **Final** needs a value on the last expected day (last calendar day for DFF, last weekday for SP500 and T10Y2Y).
- **A holiday is the only explanation accepted**, and only with all of this: the last weekday is Good Friday or Memorial Day, the trading day before it has a value, and a later value exists. No other US market holiday can be a month's last weekday (31 December is a trading day even when New Year's Day is a Saturday). DFF has a value for every day, so nothing explains a gap there.
- **Otherwise blank, in two kinds**: not published yet (nothing later exists; wait) and missing at the source (later values exist; the message says so). An earlier day's value is never written.
- Checked against FRED's public histories on 2026-12-25: 869 month ends of DFF, 120 of SP500 and 606 of T10Y2Y. The last expected day has no value in 14 of them, each time one of the two holidays, listed with a blank. The stricter rule therefore changes no published month end.
- An unscheduled closure on the last weekday of a month has not happened in these histories. It would leave the month blank and named, which is the safe side: the program cannot know what happened.
- The merge contract (#008) is unchanged. A blank keeps the stored value, also here.
- The Yahoo backfill (not offered) does not fill such a month either. Its own daily rows are still reduced to the last close they have; that code is not reachable and was left as it is.

## 011 — A year left out by a source is named, not refused — 2026-12-25 — Claude Code

The download stops when a source fails, or has nothing at all for a period in which the series is published. In between lies an answer that is accepted but lacks a long stretch. In the canonical workbook's history no gap is longer than one month (October 2025), so twelve months or more without a value, after the series began and more than three months ago, are treated as a fault of the source.

It is a note in the completion message, not a refusal: a merge keeps the stored values, the other columns are good, and a series the source has ended would otherwise block every long download for good. The web app uses the same rule and calls such a dataset partial.

## 010 — A month-end value needs proof that the month's end is published — 2026-12-25 — Claude Code

M, N and O hold the last daily value of a month. Until now the previous month counted as finished once the PC's date was the 1st, so a value from two or three days before the month's end was written as final. The rule is now about what FRED has published, not about the calendar:

- (Corrected by #012: a later day is not enough.) A month is final only when FRED has a **value** for the month's last expected day or for any later day. The last expected day is the last calendar day for DFF (a seven-day series) and the last weekday for SP500 and T10Y2Y. Holidays are not listed in the program: when the last weekday is one, the first value of the next month settles it.
- A "." is not proof. FRED uses it for a day without a value, and the program cannot tell a holiday from a day that is not published yet. The price is one more business day of waiting after a month that ends on a holiday.
- No grace period. Publication can be late, and a fixed number of days would then declare a provisional value final.
- To have later days to look at, the daily series are requested ten days past the last month (longer than any market closure since these series begin). Those days are evidence only.
- One date for a whole run, New York's, from the click to the merge. FRED's days are New York days and Statistics Canada also publishes in Eastern time; the PC's date can be a day ahead while New York still trades.
- The merge contract (#008) stays: a blank keeps a stored value, except in the current month. A kept value may be an earlier provisional one, so the completion message says so.
- The optional Yahoo backfill (not offered) does not fill a month FRED is still publishing.

Not checked, because no live source was called: at what hour FRED adds a day, and whether it lists every holiday with ".". The rule depends on neither.

## 009 — Text in the raw sheet is written as literal text — 2026-12-25 — Claude Code

A merge reads the raw sheet with `Value2`, clears it and assigns everything again. `Value2` returns only the value, so a cell with the text `=1+1` passes the "contains formulas" check, but Excel reads assigned text as if it were typed. Checked in desktop Excel (16.0.20625): `=…` becomes a live formula; `2024`, `3.10`, `1/2`, `Jan 2020`, `50%`, `TRUE` and `#N/A` become numbers, dates, logical values or errors, some with a new number format; a leading apostrophe is dropped. Text starting with `+`, `-`, `@`, a space, a tab or a full-width sign stays text there.

- Text is preserved, not refused. The raw schema is a date and eighteen numbers, but the merge promises to keep every stored value, and an apostrophe in front makes Excel store any text exactly, whatever the cell's format. The apostrophe is Excel's own "this is text" mark: it is not part of the value and formulas do not see it.
- Every text gets it, instead of only the texts Excel would convert: the program does not need to know Excel's (language-dependent) rules. The nineteen default headers are the exception, so that the header cells of an ordinary workbook do not change.
- The mark counts towards Excel's 32,767-character limit, so longer text is refused with its cell or column ID before anything is cleared.
- The raw area is read back and compared, value and type, before Save. This is a safety net for what is not known, not the validation: the refusals above come before ClearContents.

Cells that hold a formula are refused as before.

## 008 — Merge cell by cell, by month and by header — 2026-12-24 — Claude Code

v0.4.0 merged whole rows keyed by the exact date. A blank in a downloaded row therefore erased the stored value, and FRED returns S&P 500 values only for about ten years: re-downloading older months removed values that cannot be downloaded again. The contract is now:

- Blank keeps, value replaces. "No value" is only an empty cell; 0 is a value. The program cannot tell "outside the source's window" from "withdrawn by the source", so it never deletes in merge mode; Replace all rows, or clearing the cell, does.
- The one exception is M/N/O (DFF, SP500, T10Y2Y) of the unfinished month: they are blank by design, and a stored mid-month value must not survive as a month-end value. The same "today" decides this for the download and the merge.
- Rows match by (year, month) in the workbook's own date system. A matched row takes the downloaded first-of-month date; a month that was not downloaded keeps its date cell. Two stored rows for one month are refused: choosing one would discard data.
- Columns match by header (config.toml name, or the default template's name for that ID), because the sheet records nothing else about its order. Anything that is not a one-to-one match is refused rather than guessed; the only series that may be absent is one whose column is entirely empty, as in a v0.2.0 workbook. Headers in config.toml that could mean two series are refused even for an empty sheet, because the next merge could not read them back. An empty sheet has nothing else to match, and Replace all rows needs none of it.
- Excel error cells arrive through Value2 as integers and would be written back as numbers, so they are refused unless the download replaces them.

Known limits, unchanged by this decision: a header Excel converts when it is written (such as `10-2` or `2024`) is not recognised at the next merge and is refused; text that starts with `=` in a stored raw cell is written back as a formula (both resolved by #009); a sheet whose only content is one row without headers counts as empty.

All refusals happen before the sheet is cleared. Real Excel, on disposable copies: with the old code the first three S&P 500 months were erased; now column N is unchanged, and formulas, formats, names, charts and structure are preserved.

## 007 — Preservation contract for a public (uncalculated) workbook; chart caches kept empty — 2026-11-23 — Claude Code

The opt-in real-Excel regression failed after the public copy was introduced (R3). Investigation on disposable copies of the canonical workbook (`7df41a…`, recovered from Git history) and the public copy, with real Excel: on the canonical workbook the writer preserves every formula, effective format, name, chart definition and structure, and leaves model results untouched (only the 6,377 array markers of #006 and five `TODAY()` cells differ). The public copy, by design, has no cached results and `fullCalcOnLoad`, so Excel calculates it as it opens; byte-level cached-value equality cannot hold there. The test now asserts the real contract (formulas by anchor text, effective formatting through the column style, structure, names, chart definitions without caches, raw values outside the written months, and model results when the source is already calculated).

That investigation found one genuine defect: removing the chart cache elements made Excel discard chart 1's legend-entry customizations on its first save, write or not. The public scrub now keeps each cache element with only its format code and point count; after Excel saves, its chart definitions equal the canonical's. #004's calculation suppression is unchanged: reopening the written workbook recalculated it to exactly the full-recalculation result.

## 006 — Compare actual array results across Excel serialization — 2026-09-15 — Release audit

The final canonical workbook is the user's explicitly approved save, SHA256 `7df41a06452c854b3a4f5536b7b648b64d936513a999a3c2eaa12cddc250f8c1`. Retain BC1358 exactly; the final instruction supersedes the earlier requirement that it be blank. Canonical raw data is FRED-only, while Yahoo remains opt-in at runtime. User-approved chart/date controls and formatting are part of the preservation baseline.

The latest user workbook stores empty `<f ca="1"/>` markers inside dynamic-array result ranges. openpyxl exposes them as `=`; desktop Excel removes the markers when saving. All 6,377 affected cells retained identical cached values and formats in the disposable-copy audit. This is a serialization difference, not a change to the anchor formula or its result.

The regression now resolves an empty marker to its cached value only inside a declared array range and outside its anchor; an empty formula elsewhere fails. Real anchor formulas and all formatting/structure remain compared. Added comparison of all cached model values strengthens preservation coverage. Offline fixtures prove real value/formula mutations still fail equivalence. No production writer behavior changed.

## 005 — Final schema and optional Yahoo history — 2026-09-15 — User / Codex

**Status:** Accepted; supersedes the default ordering in #002 and the blanket supplemental-source exclusion in #003. FRED's business-use permission gate remains. The user replaced the blocked Stooq requirement with direct Yahoo ^GSPC chart JSON; no Stooq implementation or further Stooq probing was performed.

**Schema:** A–O unchanged, P/Q Treasury monthly averages, R/S headline/core PCE. Economic series definitions now map explicit stable IDs to source IDs; physical positions and header text never determine identity. Adopt the user's manually corrected reference without editing its formulas, formatting or data. USREC recession mismatches are documented manual corrections, never runtime writes to model sheets.

**Optional source:** false is normal FRED-only behavior with zero Yahoo calls. true fetches FRED first, obtains Yahoo raw daily Close in America/New_York trading dates, and fills only missing observations; FRED always wins. Missing config section defaults false. Use existing requests/python-dateutil plus stdlib; UTC epoch arithmetic avoids Windows pre-1970 fromtimestamp errors. No adjusted-close, yfinance, pandas, authentication crumb, other index or new key.

**Request evidence:** explicit period1/period2, interval=1d, User-Agent=CPI-Webscraper/0.3.0 and Accept=application/json worked; unidentified requests returned 429. Earliest valid Yahoo observation was 1927-12-30; dates before that remain blank. This is optional unofficial Yahoo historical/predecessor-index data, not professionally licensed FRED history, and its availability may change.

**Validation rule:** up to six earliest completed months from the actual returned FRED reference window, at least three required. Short/history-only requests get additional FRED reference history solely to establish overlap. Exclude the current incomplete month from overlap checks. Absolute tolerance is 0.005 index points, half the 0.01 published precision of FRED SP500, with no relative tolerance. Validate before merge/write and fail on unavailable or inconsistent Yahoo data. Never silently fall back in true mode.

**Live evidence (2026-09-15):** 120 completed months from 2016-09 through 2026-08; maximum absolute difference 0.000234375000218 points, maximum relative difference 5.33244905235e-8. The observed FRED boundary was 2016-09; it is never hardcoded. Implemented merge transitioned from Yahoo 2016-08 = 2170.949951171875 to FRED 2016-09 = 2168.27. Earlier data begins in 1927-12; the 1913 monthly grid is unchanged.

| Month | FRED EOP | Yahoo raw Close EOP | Absolute difference |
|---|---:|---:|---:|
| 2016-09 | 2168.27 | 2168.27001953125 | 0.000019531250 |
| 2016-10 | 2126.15 | 2126.14990234375 | 0.000097656250 |
| 2016-11 | 2198.81 | 2198.81005859375 | 0.000058593750 |
| 2016-12 | 2238.83 | 2238.830078125 | 0.000078125000 |
| 2017-01 | 2278.87 | 2278.8701171875 | 0.000117187500 |
| 2017-02 | 2363.64 | 2363.639892578125 | 0.000107421875 |
| 2026-06 | 7499.36 | 7499.35986328125 | 0.000136718750 |
| 2026-07 | 7489.72 | 7489.72021484375 | 0.000214843750 |
| 2026-08 | 7686.14 | 7686.14013671875 | 0.000136718750 |

Sources: [Yahoo chart endpoint](https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC), [FRED SP500](https://fred.stlouisfed.org/series/SP500), [FRED USREC convention](https://fred.stlouisfed.org/series/USREC).

## 004 — Preserve dynamic-array spills during COM writes — 2026-09-14 — Codex

**Status:** Accepted. The first real COM regression preserved formulas but Excel recalculation changed spill values and visualization formatting. Disable worksheet calculations for the private automation session before clearing/writing, retaining workbook calculation mode. The saved model cells and formatting now match the original in regression; normal user opening can recalculate later. No XML patching, formula rewrite or format repair is used. See [Excel EnableCalculation](https://learn.microsoft.com/en-us/office/vba/api/excel.worksheet.enablecalculation) and [ClearContents](https://learn.microsoft.com/en-us/office/vba/api/excel.range.clearcontents).

## 003 — Retain exact S&P semantics with a production permission gate — 2026-09-14 — User plan / Codex

**Status:** Accepted. Column N stays S&P 500 price index EOP from FRED SP500. The [source notice](https://fred.stlouisfed.org/series/SP500) restricts history to about ten years and identifies third-party permission requirements. Organizational rights must be confirmed before production approval; S&P was excluded from live implementation checks. No provider/licensing project, Yahoo/yfinance endpoint, benchmark substitution or fabricated historical data is in scope. Deep S&P history remains unsolved.

## 002 — Stable IDs and a minimal private TOML — 2026-09-14 — User plan / Codex

**Status:** Accepted. All nineteen IDs are required exactly once; headers/order are presentation settings. Preserve default A–Q roles and append R/S. Root config contains the API key and is ignored, with a blank committed default. Safe key persistence preserves comments/schema; invalid existing configuration is never replaced. Literal headers prevent Excel formula injection; unconventional TOML key/table layout may require manual key editing. Custom order/sheet does not authorize downstream formula changes.

## 001 — Small Windows desktop architecture and Git recovery — 2026-09-14 — Codex

**Status:** Accepted. Use Python 3.11–3.14, focused modules and desktop Excel COM. Keep openpyxl for read-only regression inspection, not production writes. [pywin32 312](https://pypi.org/project/pywin32/312/) and other current exact pins were verified from PyPI; no global post-install or admin tooling. Native monthly Treasury series avoid unnecessary daily aggregation. StatCan uses its [supported WDS API](https://www.statcan.gc.ca/en/developers/wds/user-guide); FRED uses [documented observations](https://fred.stlouisfed.org/docs/api/fred/series_observations.html).

The supplied local folder had no Git metadata. Authenticated remote metadata confirmed private `elmatthe/CPI-Webscraper`; its main HEAD was `d39d426abd6bd5c3b7198d1fb5c9c935b2a8c583` with only README tracked. Initialized the requested feature branch, fetched origin and attached it to that baseline with a mixed reset, preserving every local working file. Existing local project contents are intentionally included in this feature branch. Main is untouched.
