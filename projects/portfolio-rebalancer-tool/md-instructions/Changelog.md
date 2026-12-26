# Portfolio Rebalancer — Changelog

## Unreleased — 2026-12-25 (rates, prices and notes at the edges; web and desktop)
- **The rates of one plan come from one central bank and one day.** A currency added later could be valued with the
  ECB beside others from the Bank of Canada, and Monday's rate of one currency was combined with Friday's of another.
  All currencies in use are loaded together now, for the last day that has them all, from the ECB if the Bank of
  Canada has none. Two banks or days are used only when neither has one, and the plan names them. Fixings more than
  7 days old or dated in the future are not used, also in a window or page that stays open for days.
- **Older prices are accepted one by one.** "Use these older prices for this plan" covered every later older price too,
  on the desktop until the program was closed. It covers the prices that were shown; another holding, date or price is
  asked about again. The desktop names them in its question, and no longer repeats it when only the budget is missing.
- **Notes on funding describe the whole shares that are shown**, not the fractional plan: an account could buy 400 with
  no sells of its own without a word, and amounts were those of the fractions. When every sell is less than one share,
  the plan says why nothing is bought.
- Targets that add up beyond the range of a number sold every holding, and a price of 1e-310 bought "inf" shares. Both
  are refused with the reason.
- Desktop: only the digits 0 to 9 are digits, as on the page. A file with full-width or Arabic digits was planned here
  and withheld there.
- **Keys and settings:** a `keys.json` that cannot be read was replaced without a word by the next key you saved. It is
  reported at the start and kept beside the new file. A plan limit of 0.5, or a damaged one, no longer stops every
  request.
- A price answer that is cut off, names another symbol, leaves a figure out or cannot be read for any other reason is a
  failure of that source, and the next one is asked. "Check again" clears a limit only after a good answer.
- Every other plan is unchanged (39,122 random plans on the page and 7,825 here: the same trades and amounts).

## Unreleased — 2026-12-25 (setup and launcher)
- **Setup repairs any damaged package.** Only the packages named in `requirements.txt` were checked, by importing
  them. The files of every installed package are now compared with its own list, all packages have a fixed version,
  and the environment is built again when reinstalling is not enough; the old one returns if that fails.
- **Starts from a network folder** (`\\server\share`), which failed before with a wrong message.
- A folder path that is too long, an incomplete copy (a program started inside the ZIP), a read-only folder and
  characters that Python cannot use in a path are named, with what to do.
- The program's own exit code is passed on, and the log is mentioned only when this start wrote one.

## Unreleased — 2026-12-25 (paid for to the last cent; web and desktop)
- **No plan costs more than the cash, at any size.** Whether a share fits was decided with an allowance of 1e-12 of
  the cash, 0.10 at 100 billion: 0.49 and 0.70 shares for 100,000,000,000.00 came to 100,000,000,000.04 with "0 left".
  The fractional plan allowed 1e-9, 100 at that size, and said nothing. Both now use exact decimal arithmetic.
- A converted price keeps a margin for the rounding of its exchange rate only (2^-52), always less than one share.
- Amounts of 10,000,000,000,000 or more are refused in both modes: 15 digits hold every cent below that, not above.
- Some plans above about 100 billion never finished, because a share was added and taken away again for ever.
- 10.9999999999 shares are ten whole shares; eleven were sold.
- Ordinary plans are unchanged (28,573 random ones with budgets from 100 to 1 million: all the same shares).

## Unreleased — 2026-12-25 (cash, exchange rates and files; web and desktop)
- **Whole shares never cost more than the cash.** The plan was adjusted one share at a time, at most 100,000 times,
  and then left as it was: a 4,000 share sold beside a 2-cent stock listed 13,000 of buys for 12,000 of sells, and a
  745,000 share that cannot be sold in part, 92,896 of buys for nothing. The same steps are now taken together, so
  none is left out. Budgets from about 100 million that fit exactly are spent in full. A price too small to count
  its shares exactly is refused with the reason. Every other plan is unchanged.
- **A typed exchange rate stays with the currency it was typed for.** "USD per 1 CAD", typed while reporting in USD,
  changed the base of every rate: back in CAD all foreign holdings were revalued (40,816.33 instead of 40,200.00) at
  rates still labelled "Bank of Canada". A typed rate now applies to its pair in that reporting currency only.
- Without official rates, holdings in the reporting currency are valued (no rate is needed) and a typed rate works.
  Both were refused. "Reload official rates" keeps the rates in use when nothing arrives; the desktop dropped them.
- An emptied box goes back to the official rate, and the desktop says when a typed rate is not a number. A CAD
  holding names the bank as the source of its rate instead of "base", and a rate from two banks names both.
- **A holdings file is imported whole or refused.** A file of 60 holdings became 50 with "Imported 50 holdings", and
  the plan scaled the remaining targets to 100%. More than 50 holdings, or a row with more values than columns
  (`1,234` without quotes), is refused and the list stays as it is. Rows without a ticker, unknown account types and
  unusable numbers are named. `tfsa` is the TFSA, and a target column goes before a weight column.
- **CSV files:** the plan and the holdings file start no formula in a spreadsheet that separates at `;` or tabs, or
  whose text import ends a row at a line break inside quotes. The website's holdings file keeps "+10" as typed, so
  it can be read back.
- Prices: an unfinished session's price in a saved copy is not used as its close later on (shared market-data code).

## Unreleased — 2026-12-24 (export and key safety, desktop)
- "Export holdings" neutralises text a spreadsheet would run as a formula (a ticker, share count or target
  that came from an imported file), as the plan export and the website already did, and also where a
  spreadsheet set to ";" or tabs would start a new cell inside a text. Plain numbers, with or without a sign,
  an exponent or a percent sign, are written as typed.
- Provider keys are never sent on when a provider redirects to another address; the request counts as refused
  and the next source is tried.

## Unreleased — 2026-11-23 (PR 46 application fixes)
- Budget and sell proceeds are now never exceeded, even by less than a cent (web and desktop). A cent of
  tolerance let a New Money plan buy $100.009 on a $100 budget (a holding $0.009 overweight), shown as $100.01;
  Rebalance could spend $0.004 more than its sells. Any excess beyond floating-point rounding is now scaled
  away; the "scaled down" warning still appears only when the excess is over a cent.
- Negative shares or target percentages now withhold the plan in both the web and desktop apps ("shares and
  target must be numbers of 0 or more"). Before, a target of -10% produced a plan selling more shares than held
  (a 110% / -10% split sold 12 of 10 shares).
- Desktop: clicking "Use these rates" without editing no longer relabels the loaded exchange rates as "entered
  by you" (the dialog compared its 6-digit display with the full-precision rate), so notes and exports keep the
  real source and the full-precision rate.
- Tests: hand-calculated expectations for FX direction, whole-share rounding, New Money, sell-only, single
  asset, cash-only and 0% target cases, run on both engines, plus 12 web/desktop parity cases and export
  read-back.

## v1.4.0 — 2026-11-04 (candidate; not released)
- After independent review: Windows now gets a time-zone database (`tzdata`), without which
  every exchange's date silently fell back to UTC there. Exports state the source order each
  price was requested under, which a later reorder no longer rewrites. A pause Yahoo Finance
  asks for longer than two hours is honoured (up to 24 hours at a time), not cut short.
- Market data now follows one ordered list of sources, the same as on the website:
  Yahoo Finance through the site's data gateway (no key; first by default) and the
  providers you add with your own key. "Sources…" shows the list: move a source with Move
  up / Move down, Alt+Up / Alt+Down or by dragging; switch sources on or off. The order is
  saved in files/runtime/market-data-settings.json.
- Each holding is priced by the first source in the list that covers it and gives a usable
  price; the next is tried only if it cannot. A source is never asked while its key was
  rejected, its daily or monthly limit is recorded, or Yahoo Finance is pausing. Each
  holding, the plan notes and the exports say which source priced it and why earlier ones
  were skipped or failed. A new key joins the list below Yahoo Finance, never at the top.
- Yahoo Finance requests go one at a time, are reused for 10 minutes, and pause after any
  "slow down" answer (the pause survives a restart). No browser or local server is needed.
- Removed "Price source", "If the chosen source cannot price a holding…" and "Remove
  international examples". The fourteen sample holdings are unchanged.

## v1.3.0 — 2026-11-03
- Sample portfolio: fourteen ordinary holdings (targets total exactly 100%): the ten
  Questrade holdings with targets scaled to 90%, then 7203.T, SAP.DE, VOD.L and 600519.SS
  with one share and 2.5% each. YNVD.NE in the sample; YNVD.TO remains a supported alias of
  the same Cboe Canada ETF.
- Removed the separate "International currency tests" group and its "Price test rows" /
  "Remove test rows" buttons. "Get prices" covers every active holding and, when it
  finishes, names each holding still without a usable price. "Remove international
  examples" removes the four sample rows only while they are unchanged.
- The estimate names listings outside Canada and the US before any request.
- "My price" refuses minor-unit codes (GBX) and loads the official rate for a new currency.
- Plan freshness uses the market-data clock (identical in production; testable).

## v1.1.1 — 2026-11-02
- Built-in fallback exchange rates (used only when live FX is off or unavailable) were stale
  approximations (CAD 0.74, JPY 0.0067, CNY 0.14 USD per unit; up to 7% off). They are now the
  Bank of Canada daily average rates for 2026-10-30, and a warning names that date whenever a
  multi-currency plan uses them without live FX.
- Web tool (same release): exchange rates come from the Bank of Canada (ECB fallback) and are
  editable; live prices use the visitor's own free Alpha Vantage key; every price and rate shows
  its source. The public Yahoo CORS relays were removed (unreliable; Yahoo's terms do not permit
  that use). The calculation engine is unchanged and still matches `core.py`.

## v1.1.0 — 2026-09-28
- Replaced `setup_and_run.bat/.command` with the standard one-click launchers
  `Setup_and_Run-portfolio-rebalancer.bat/.command` and `scripts/bootstrap.py`: a repo-root `.venv` is
  proven (exact pins, imports, `pip check`) before each launch and repaired only when needed;
  healthy launches no longer reinstall packages. Python 3.11-3.14 is found first (never the
  Microsoft Store alias) and installed per user only with consent (no all-users option).
- Bumped `yfinance` 1.3.0 -> 1.7.0 (verified live for US, `.TO`, `.L` pence and `=X` FX).
- Web tool: moved to the shared Yahoo transport (multiple CORS relays with health tracking,
  retry and payload validation) after the single keyless proxy stopped working; ticker checks
  no longer run on page load; added CSV/XLSX export. Algorithm parity with `core.py` is tested.
- Moved tests to `files/tests/`; `pytest` is no longer installed into the user environment.

## v1.0.1 — Mon 06/15/2026
- Fixed the Windows launcher: `setup_and_run.bat` failed at `Checking for Python...`
  with `: was unexpected at this time.` Literal parentheses inside parenthesized
  `if (...)` blocks (`(Y/N):`, `(all users)`, `(winget)`) were parsed by cmd as command
  groups; replaced/removed them so the block parses correctly.
- Fixed Yahoo Finance data fetching: bumped `yfinance` from `0.2.51` to `1.3.0` (the same
  version the Stock Data Dashboard fetches with successfully). The old version no longer
  performs Yahoo's required crumb/cookie handshake, so every request returned
  `429 Too Many Requests` / `Expecting value: line 1 column 1 (char 0)`. Pinned
  `pandas==3.0.3` and `numpy==2.4.6` to match the Dashboard's validated stack.
- Replaced security-prompt-bypass wording in the launchers and README with neutral
  guidance to consult IT if unsure.

## v1.0.0 — Mon 06/08/2026
- Restructured the program into a clean, downloadable repo (`portfolio-rebalancer-tool`)
  with a minimal root: `README.md`, `setup_and_run.bat`, `setup_and_run.command`, plus
  `md-instructions/` and `scripts/` folders.
- Split the program into focused modules under `scripts/portfolio_rebalancer/`
  (`core`, `fx`, `pricing`, `ticker_helper`, `export`, `ui`), with `scripts/main.py`
  as the entry point.
- Added cross-platform setup launchers: install Python only if missing, build a local
  `.venv`, install pinned dependencies, and run the tool. The same file re-launches the
  tool on later runs.
- Pinned all dependencies in `scripts/requirements.txt` (`openpyxl==3.1.5`,
  `yfinance==0.2.51`, `pytest==8.3.4`).
- Wrote a non-technical README covering the tools used, download from the website/GitHub,
  setup, and usage.
- Carried over the live ticker/currency verification messaging (Verified / warning hints)
  in both the desktop tool and the web tool.
- Website: the project-page download button now serves `portfolio-rebalancer.zip`
  (a zip of this folder) instead of a single `.py` file.

### Inherited from the previous Portfolio_Rebalancer build
- Two modes (New Money / Rebalance) and three invariants (budget cap, sell-funds-buys,
  cross-account funding warnings).
- Per-row currency selection and FX conversion to a reporting currency.
- Optional live prices/FX from Yahoo Finance with graceful fallback.
- Optional Account Type column and CSV/Excel export.
