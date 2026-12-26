# Browser and desktop parity (2026-11-04, updated 2026-12-25)

What each version of the four tools does, where they differ, and why. "Equivalent" means
the same rules and results, checked by an automated test named in the last column.
Differences are deliberate and listed; none is hidden by a passing test count. Windows,
macOS and Excel behaviour is **not** verified by these Linux tests (see the last section).

## Providers (Rebalancer and Stock)

| Provider | Web | Desktop | Notes |
|---|---|---|---|
| Alpha Vantage | Quotes (Rebalancer), daily/weekly history and snapshot (Stock) | Quotes and history | User's own key; burst vs daily notices classified (fixtures `alphavantage-notices.json`). |
| Marketstack | Quotes (Rebalancer) | Quotes and daily history (Stock) | User's own key; free plan 100 requests/month for testing and evaluation; YNVD (Cboe Canada) is a recorded coverage gap. **Difference:** the web lists Marketstack as latest prices only (never asked for history there); the desktop uses its history. |
| Finnhub | Quotes (Rebalancer, US; international on paid plans) | Quotes | User's own key. |
| Alpaca | **Unsupported** | Quotes and history (US, IEX feed on Basic) | The key secret is a trading credential: never in a web page. |
| Massive | Deferred | Deferred | Needs the owner's written confirmation of Market Data Terms §1 (see `PROVIDER_MATRIX.md`). |
| Yahoo Finance (no key, site's data gateway) | Quotes (Rebalancer), daily history and snapshot (Stock) | Quotes (Rebalancer), daily history (Stock) | Same gateway contract, symbol mapping, answer checks and error meanings (`keyless.js` / `gateway.py`, tables parity-tested); one request at a time; pause after any slow-down answer kept across reloads/restarts. Desktop sends no `Origin` (the production gateway allows that). Tests: `market-gateway.test.mjs`, `keyless.test.mjs`, `test_desktop_gateway.py` (desktop package against the real Worker code), `freesource.test.js`. |
| **Ordered source list** | ✔ | ✔ | **Equivalent** — same defaults (Yahoo Finance first, keys join below it), moves, on/off rules, key add/remove notes, legacy migration, per-request plan (operation, coverage, availability) and failure wording: `test_source_list_changes_identical`, `test_source_plans_identical_for_every_ticker_order_state_operation_and_platform`. Editor: web `sources-ui.js` (drag, Move up/down, arrow keys, Home/End) — desktop `sources_tk.py` (drag, Move up/down, Alt+Up/Down, Alt+Home/End). Saved: web `localStorage` (shared by both web tools); desktop `files/runtime/market-data-settings.json` (per app). Identical on Windows and macOS (no platform-specific code). |
| Stock history frequency rule | Run frequency = first usable history source's frequency; others skipped | Sources coarser than the chosen analysis frequency skipped (series are resampled) | **Different by design** (the desktop resamples, the web does not); both never mix frequencies silently. Tests: `sources.test.js` §7, `test_provider_source.py`. |

Never more than five personal-key providers; keys stay in the browser (session storage
unless "remember") or on the desktop (`keys.json` only when remembered, permissions 600)
and are never sent to the gateway. No shared or owner key, no public relay, no scraping.
Quotes are never presented as real time.

## Portfolio Rebalancer

| Capability | Web | Desktop | Verdict / test |
|---|---|---|---|
| Engine (modes, invariants, hold band, weights) | ✔ | ✔ | Equivalent — `test_engine_parity.py`, `test_financial_reference.py` |
| Valuation readiness gate, freshness, user-supplied prices | ✔ | ✔ | Equivalent — `test_market_data_parity.py` (`valuation`, `freshness`) |
| Whole-share option, cash left | ✔ | ✔ | Identical, and never above the cash available, in exact decimal arithmetic up to the largest amount accepted (below 10 trillion) — `test_market_data_parity.py` (`whole`), `test_rebalancer_reference.py` (exact reference, extreme price spreads, very large budgets) |
| Instrument identity and routing | ✔ | ✔ | Equivalent — `test_market_data_parity.py` (`resolve`, `route`, `catalog`) |
| Sample: 14 ordinary holdings (targets 100.0%, YNVD.NE, four international at 1 share / 2.5%), no prices | ✔ | ✔ | Identical — `test_sample_portfolio_identical` |
| One *Get prices* for every holding (no separate international group), incomplete holdings named | ✔ | ✔ | Equivalent — `rebalancer.test.js`, `test_ui_smoke.py` |
| 14-holding plan with identical reference prices and FX (JPY, EUR, GBP pence, CNY) | ✔ | ✔ | Equivalent to 1e-12 — `test_sample_plan_identical_with_reference_prices` |
| International sample holdings are ordinary rows (no *Remove international examples*, no tag) | ✔ | ✔ | Identical — `rebalancer-sample.test.mjs`, `test_model.py`, `test_sample_portfolio_identical` (sample schema v3) |
| Prices from the ordered list; fallback shown per holding and in exports (*Sources tried first*, *Sources skipped*, *Source order*) | ✔ | ✔ | Equivalent — `rebalancer.test.js`, `freesource.test.js`, `sources.test.js`, `test_model.py`, `test_ui_smoke.py` |
| Provider notice and error classification | ✔ | ✔ | Equivalent — shared fixtures `fixtures/providers/*.json` |
| Automatic price on ticker commit | ✔ (Enter/Tab/blur) | ✔ (Enter/Tab, or *Get prices*) | Equivalent behaviour |
| FX | BoC daily (ECB fallback), editable | Same | Identical rule (`fxQuote` / `fx_quote`): a typed rate belongs to one pair and is used only in that reporting currency; official rates are never rewritten; the reporting currency needs no rate — `test_rebalancer_exchange_rates_match_and_follow_the_stated_rule`, `rebalancer-inputs.test.js`, `test_ui_smoke.py`. Both ask for all currencies in use at once and take one bank and one day, at most 7 days old: `test_fx_latest.py`, `official-rates.test.mjs`, `test_official_rates.py`. The web keeps the last answer (an hour, or while no bank answers); the desktop asks at every start |
| CSV / Excel export with provenance | ✔ | ✔ | Equivalent columns (`rebalancer.test.js`, `test_model.py`) |
| Holdings CSV, import and export | ✔ | ✔ | Same rules in the same words (`holdings-file.js` / `holdings_file.py`): over 50 holdings or misplaced values refused, everything left out named — `test_rebalancer_holdings_files_are_read_the_same_way` |
| CSV import of the user's own prices | ✔ | — | Web only (the desktop has *My price* per holding) |

## Stock Comparison & Analytics

| Capability | Web | Desktop | Verdict |
|---|---|---|---|
| Return type | Log returns | Simple or log (setting) | Different by design; documented |
| Correlation, beta, regression | Exact shared intervals (same previous and current date; same ISO weeks or months), ≥ 3, variance guard | Same rule (`compute_interval_returns`, 0.6.0); pairs with fewer than 3 shared intervals are left blank and named in the log | Identical on a cross-market holiday fixture — `test_desktop_and_browser_give_the_same_correlation_and_beta` |
| Risk-free rate in log-return mode | ln(1 + rf) / P subtracted from log returns | Same in Log returns mode; rf / P in Simple returns mode | Identical Sharpe and alpha — `test_log_mode_sharpe_and_alpha_use_a_log_risk_free_rate_like_the_browser` |
| Split-like moves on unadjusted closes | Excluded with reason, only where the closes are or may be as traded | No detector: uses the provider's adjusted close where one exists (Marketstack, Alpaca, Alpha Vantage weekly); Alpha Vantage daily windows are as traded | Different; desktop limitation documented |
| A price for every period (annualized figures) | Uneven series: withheld with the reason; one gap: ≈ | Same rule; one gap: said in the log and warnings | Identical rule (`spacing.js` / `spacing.py`) — `test_market_data_parity.py`, `test_uneven_series.py`, `stock-files.test.js` |
| One kind of price per series; prices without it left out, counted and dated | ✔ | ✔ | Same rule — `series-completeness.test.mjs`, `test_uneven_series.py` |
| Session still trading when the source was asked | Its price is not a close and is left out, also when a saved copy is read later | Same | Identical table and margin (`sessions.js` / `sessions.py`) — `bar-finality.test.mjs`, `test_bar_finality.py`, `test_market_data_parity.py` |
| Start of the period | Horizons: the last close on or before the start day, 31 December for YTD (`horizon-base.test.mjs`) | Dates: the first price on or after the start date entered | Different by design: a horizon is measured like a published one-year or YTD return, a date is taken as entered |
| Weeks and months | The source's own weekly or monthly prices | Made from daily prices; one that the end date or the file cuts short is left out and named in the log (`test_completed_periods.py`) | Desktop only (horizons end today) |
| Sharpe ratio of returns that do not vary (deviation ≤ 1e-9) | Not defined | Not defined | Same rule: `stock-fixes.test.mjs`, `test_calendar_alignment.py` |
| Short-sample caveat (less than six calendar months), 1-day horizon | ≈ marks; 1D compares the two latest sessions only, no annualization; a missing session between them leaves the security out, and a return not shown to be the latest session's is marked (`one-day-continuity.test.mjs`) | — (one return is not annualized) | Web only |
| A security that cannot be used | Left out with its reason, the others keep their results | Same | `one-day-and-splits.test.mjs`, `test_uneven_series.py` |
| Calendar alignment | Per-series returns | Per-series returns (fixed in 0.5.0) | Equivalent |
| FX normalization | BoC (ECB fallback), one request for every currency, ≤ 7-day-old fixing, no back-fill | Same (ECB fallback added in 0.6.0); the source of each currency's rates is in the log and the Excel Settings sheet | Same provider and dated rates on identical answers — `test_desktop_and_browser_take_the_same_historical_rates` |
| Offline / demo | CSV import, synthetic demo | Offline CSV folder | Comparable |
| CSV dates, currencies, duplicates | YYYY-MM-DD only; one currency per ticker | Same; pence and pound rows of one ticker are converted row by row | Same rule, desktop also converts mixed units |
| CSV numbers | A comma only as an unambiguous thousands separator; a row with extra cells is refused | Same | Same rule since 2026-12-25 (the web removed every comma before: `"12,50"` was 1250) — `csv-numbers.test.mjs`, `test_offline_csv_validation.py` |
| Period not fully covered by the source | Horizons end today, within every source's reach; a late start or early end is called partial | Next source, then the series with the most prices, with its dates in the log, Data Completeness and Settings | Same limits for a late start or early end; another source is asked on the desktop only (free start and end dates) |
| Exports | XLSX/CSV/JSON | Excel (Prices, Returns, Settings), CSV, PNG charts | Comparable |
| Provenance in CSVs | Core rows unchanged, then a `#provenance` section: order at the request, source, failures, skips and reasons per ticker | Settings sheet of the Excel export and logs | Web CSVs carry more; desktop states the same in Excel |
| History from before a listing date | Removed at every read (`cutToListing`) | Removed at every read (`cut_to_listing`) | Identical — `test_listing_cutoff_identical` |

## Monte Carlo Retirement Simulator

| Capability | Web | Desktop | Verdict / test |
|---|---|---|---|
| Model step and percentiles | ✔ | ✔ | Equivalent to ≤ 2.2e-16 with shared draws — `test_monte_carlo_browser_matches_desktop` |
| Seeded generator | mulberry32 + Box–Muller | Same (port in `rng.py`) | Same failed paths and draws; percentiles ≤ 1e-9 relative (observed ~1e-15) — `test_monte_carlo_same_seed_gives_same_results_in_both_apps` |
| Spending basis (retirement-year default / today's) | ✔ | ✔ | Bit-identical conversion — `test_monte_carlo_warnings_conversion_and_growth_match_desktop` |
| Parsing rules and messages | ✔ | ✔ | 18/18 probes identical — `test_monte_carlo_text_parsing_matches_desktop_on_all_18_probes` |
| Assumption warnings, kept after "Done" | ✔ | ✔ | Identical text (same test) |
| Real-dollar values | Switchable view and CSV | Excel percentiles and CSV | Equivalent values; desktop chart is nominal |
| Export metadata (seed, generator, engine version, model, warnings) | CSV | Excel and CSV (same CSV layout) | Equivalent |
| Writing into an existing workbook | n/a | Detects content openpyxl would drop and offers a new workbook | Desktop only |
| Speed (10,000 paths × 55 years) | ~0.2 s, main thread | ~0.4 s, worker thread | Comparable |

## CPI Web Scraper

| Capability | Web | Desktop | Verdict / test |
|---|---|---|---|
| 19 columns A:S: ids, headers, order, sources, aggregation, first months | ✔ | ✔ | Identical — `test_schema_matches_the_desktop_downloader` |
| Month rules (1913 clamp, current-month ceiling, invalid input) | ✔ | ✔ | Identical — `test_month_rules_match_the_desktop`, `test_range_clamp_matches_normalize_range` |
| Daily series → latest valid observation of the month; current month blank for M/N/O | ✔ | ✔ | Identical — `test_daily_end_of_month_reduction_identical`, `test_csv_edge_values_and_current_month` |
| Month-end value only once the month's end is published; one New York date per fetch | "Not final yet" | Blank, named in the completion message; a merge keeps a stored value | Identical rule — `test_cpi_parity.py` (against the calendar and 200 random histories) |
| CSV (dates, values, blanks, headers, CRLF, UTF-8) | ✔ | ✔ (optional, beside Excel) | **Byte-identical** from the same source fixture — `test_csv_identical_to_the_desktop_downloader` (6 ranges) |
| Statistics Canada | Direct from the browser (CORS `*`) | Direct | Same vectors and validation; the web app chunks five vectors per request |
| FRED | Through the data gateway with the visitor's own key | Direct with the user's key | Same series and aggregation; the gateway allowlist is checked against the desktop |
| Without a FRED key | Canadian-only dataset (US columns blank, reason shown) | Refuses to start (key required) | Different by design |
| A source fails | Other columns kept; failed months/series blank with the reason, named in the summary, and the dataset is called partial | Whole download stops before Excel opens | Different by design (the desktop must not half-write a workbook) |
| An accepted answer leaves out a year or more of a published series | A failed part, named | Named in the completion message | Same limit (12 months) — `cpi-coverage.test.mjs`, the CPI tool's `test_sources.py` |
| Single month with a published gap (`..`/`.`) | Cell blank ("No value") | Download stops | Documented difference — `test_known_difference_single_month_with_a_published_gap` |
| Writing into an existing workbook (merge, formulas kept) | — | ✔ (desktop Excel on Windows) | Desktop only (decision 4A) |
| Preview | 12-month pages, four groups | — | Web only |

## Files for a spreadsheet

| Capability | Web | Desktop | Verdict / test |
|---|---|---|---|
| Text that could start a formula in a workbook cell | Marked at its first character | Same | Same rule |
| ... and in a CSV file split at commas, semicolons, tabs or line breaks | Marked inside the text too (`toCsv`: Stock, Rebalancer, Monte Carlo) | Same (`market_data/spreadsheet_text.py`: Stock, Rebalancer) | Identical — `test_spreadsheet_text.py`, `export-files.test.mjs`. The Monte Carlo and CPI desktop files hold no free text (their inputs are validated numbers and dates) |

## Not verified here (owner acceptance)

- Windows and macOS desktop windows at 125% and 150% display scaling (DPI awareness is
  enabled; Linux Xvfb tests check layout at 1366×768 only).
- Desktop Excel: opening the scrubbed `CPI.xlsx` (recalculation on open, no repair
  prompt), the CPI COM write and merge on a real workbook, and the Monte Carlo/Rebalancer
  workbooks in Excel.
- Real provider responses with real keys (every automated test uses mocked responses).
- Yahoo Finance answers beyond the capped live smoke test recorded in `md-instructions/Handoff.md`;
  the desktop Tk source editor's drag gesture on Windows and macOS (keyboard and buttons are
  covered by the Linux Xvfb test).
- The CPI data gateway deployed on Cloudflare, called from https://elmatthe.github.io with
  a real FRED key (it was run in Cloudflare's local runtime against the real FRED API with
  a made-up key only).
- Browsers other than Chromium.
