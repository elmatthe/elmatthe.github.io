# Calculation methodology (all four tools)

Dated 2026-11-03. Units, conventions, what changed in this release and what was kept,
known limitations, and the tests that pin each rule. Where a change could alter
previously published results, the old behaviour is the default and the new one is an
explicit option (Monte Carlo spending basis), or the change only blanks/flags a value
that was wrong (CPI current-month end-of-month values). Nothing here is investment advice.

## 1. Portfolio Rebalancer (web `assets/js/portfolio-rebalancer/engine.js`, desktop `portfolio_rebalancer/core.py`)

**Units.** Prices are in the listing's major currency unit (London pence × 0.01). Values
are converted to the reporting currency with official Bank of Canada daily rates (CAD per
unit, ECB as fallback), or rates the user typed: `value = shares × price × fx`. `fx` is 1 for
the reporting currency, else the rate typed for exactly that pair of currencies, else the
official cross rate through CAD. A typed rate is used only while reporting in the currency it
was typed for. It never changes an official rate and is labelled "Entered by you" in the plan
and exports. The official rates of a plan come from one bank and one day: the last day on which the
Bank of Canada has every currency, or else the last one on which the ECB has. Only when neither has
such a day are two banks or two days used, and a rate built from them names both. Fixings more than
7 days old or dated in the future are not used.

**Modes and invariants (unchanged).**
- *New Money*: buy-only; buys toward targets are scaled down to fit the budget.
- *Rebalance*: sells fund buys; buys are scaled to fit sell proceeds.
- *Cross-account funding*: warns when buys in one account type are not covered by sells
  in the same account type, or a ticker trades in several accounts.
- These notes describe the trades that are shown. With whole shares they are worked out again,
  because rounding moves amounts between accounts: of 20,000 in four holdings of 25% each, one
  sell of 0.67 share disappears, and 400 of buys in that account have no sells of their own.
- Trades within 0.01% of the pool are Hold. Targets are relative and divided by their
  sum (a warning states the divisor when they do not add up to 100%).
- *Rebalance with no sells* (every overweight holding inside the hold band): buys cannot
  be funded and are shown as Hold, with a warning that points to New Money (previously
  they were listed as buys funded by nothing).

**Valuation readiness (new gate, `md.valuation-readiness.v1`).** No actionable plan is
calculated unless every holding that matters (shares > 0 or target > 0) has either a
provider price whose listing currency was confirmed, or a price the user explicitly
supplied (labelled "user-supplied" in the plan and exports). Missing, mismatched,
unverified or too-old prices withhold the plan and the reasons are grouped by cause.
Freshness counts missed weekday sessions since the price's trading date, in the venue's
time zone: 0 = current; 1–3 = stale (the user must accept it); 4+ = too old. Exchange
holidays are not modelled, so a holiday can count as a missed session (conservative).
Accepting covers the prices that were shown (holding, source, date, age and price) while the
plan is changed; any other older price is asked about again.
Zero-share, zero-target rows are "not valued" and never block.

**Whole shares (option, off by default).** Buys and sells are floored to whole shares;
while the floored buys exceed the available cash, the largest buy is reduced by one share;
leftover cash then buys one more share of the holding with the largest remaining
shortfall, repeatedly, while it fits. A cheap share beside an expensive one can need millions
of such steps; most are taken together, with the same result, and none is left out.
`cashLeft` is reported. Fractional shares remain the default.

**Paid for in full.** Whether a share fits is decided in exact decimal arithmetic on the prices,
rates and budget as they are shown, not on their binary neighbours, and with no allowance. An
allowance that grows with the amount is real money for a large one: at 1e-12 of the cash, a plan
for 100,000,000,000.00 (half each at 0.49 and 0.70) bought 102,040,816,326 and 71,428,571,429
shares for 100,000,000,000.04. It now buys 102,040,816,327 and 71,428,571,428 for
99,999,999,999.83 and reports 0.17 left.
- *Converted prices.* A rate is itself a rounded quotient, so what is bought counts at the lowest
  rate that rounds to the one given and what is sold at the highest: 2^-52 of the amount, always
  less than one share and less than a cent for the largest amounts. Without it 42 CAD at 1.40
  would cost more than 30 USD. Prices in the reporting currency have no such margin.
- *Fractional plans.* The trade values add up, exactly, to no more than the budget or the sales.
  Any excess is scaled away (it used to be tolerated up to 1e-9 of the budget, 100 at 100 billion).
- *Limits.* Amounts of 10,000,000,000,000 or more are refused, in both modes: a number keeps 15
  decimal digits, so every cent below that and not above. A count of 2^51 shares or more is
  refused too, so that the margin for a rate stays below the price of a share. Targets that add up
  beyond the range of a number, and a price or rate too small to divide by, make no plan.
- *Typed numbers.* The digits 0 to 9, one decimal point, an optional sign and exponent; the same
  in both apps for every character (253,948 strings compared).
- *Shares held.* No more whole shares are sold than are held: 10.9999999999 shares are ten. Of
  hundreds of millions of shares the last one can stay unsold, when the fractional count rounds to
  just under a whole number.

**Holdings files.** Taken over whole or refused: with part of a portfolio the plan would scale
the targets that are left to 100%. More than 50 holdings, or a row with more values than
columns, is refused; rows without a ticker, unknown account types, and shares or targets the
plan cannot use are named by line.

**Parity.** Same inputs give identical plans in both engines
(`test_engine_parity.py`, `test_financial_reference.py`, `test_market_data_parity.py`).
Python 3.12+ `sum()` uses compensated summation, so the desktop uses a plain left-to-right
sum to match JavaScript bit for bit.

## 2. Stock Comparison & Analytics

**Web (`assets/js/stock-dashboard/analytics.js`).**
- Log returns between consecutive observations, keyed by exact interval (date pair, ISO
  week pair or month pair); P = 252 / 52 / 12 periods per year.
- Annualized return `exp(mean × P) − 1`; volatility `stdev × √P` (sample); Sharpe
  `(mean × P − ln(1 + rf)) / volatility`; max drawdown from the running peak of the
  chosen price basis; OLS beta and alpha of excess log returns against a benchmark.
- **Where a window starts.** With the last close on or before its start day, as published
  one-year and year-to-date returns do: the day one year (or 1, 3, 6, 9 months, 3 or 5 years)
  ago, and 31 December for YTD. Only calendar days (UTC) count, so the same request gives the
  same window at any time of the day. When that close is older than a market closure explains
  (4 weekdays, 7 in Shanghai, Shenzhen and Tokyo; 3 more for weekly and 22 for monthly prices),
  or the source has none (a new listing; at 5Y Yahoo Finance's oldest price can be a day or two
  late), the window starts with the first price after its start day. A complete year has 52
  weekly or 12 monthly returns. The price basis, splits and exchange rates of that first price
  are judged like all others. Until 2026-12-25 a window began with the first close *after* its
  start: every total missed the return of one session, and YTD that of the year's first one.
- Correlations only over identical intervals, at least 3 shared returns.
- A standard deviation of the returns of 1e-9 or less is rounding, not variance (a flat price,
  or one that grows at a constant rate): the Sharpe ratio, and correlations and beta against
  that series, are not defined. The same on the desktop.
- A close that moves by a common split ratio (5:4, 4:3, 3:2, 2, 2.5, 3, 4, 5, 8, 10, 20, or
  their reverses, within 2.5%) excludes the series, by default (`excludeSplitLike`), only when
  there is evidence that the closes are as traded. Closes the source says are adjusted for
  splits (Yahoo Finance) are never checked: a jump between them and the adjusted closes is a
  payout, such as a large special dividend. Elsewhere the series' own adjusted closes show a
  split (or a payout of that size, which looks the same; the text names both) or rule it out,
  at any frequency; without them only daily closes that are, or may be, as traded are checked.
  Weekly and monthly moves and moves across a hole are price moves. No synthetic adjustment
  factors are applied. The desktop has no such check.
- A security that is left out is listed with its reason; the others keep their results.
- Prices over less than six calendar months, by more weekdays than a closure explains, mark
  annualized figures with ≈ and a caveat: always at 1M and 3M, never at 6M when the prices are
  complete (the earlier limit of 182 days marked three runs in four). A 1-day horizon compares
  the two latest sessions and shows no annualized return, volatility or Sharpe (a single
  return): a security whose last price is older than a market closure explains, or that has no
  price for the session before, is left out with its date, and returns of different days are
  named with their dates. Weekends and the scheduled holidays of New York and Toronto are known
  (`holidays.js`: the exchanges' published rules, no list to maintain). On those exchanges any
  other weekday without a price between the two is a missing session: the security is left out.
  After the later price it means that the return is not the latest session's: it is kept and
  marked. On other exchanges a weekday without a price can be either, so the return is kept and
  marked "not confirmed". Marked returns are named in the status, under the table and in every
  export, and are never the best return. An unscheduled closure, such as a day of mourning, is in
  no rule: New York returns that span it are left out until two later sessions exist.
- In-progress bars (today, this week, this month) are excluded. A daily price is a close only
  if the source was asked after that session: the exchange's closing time plus two hours. The
  time of retrieval decides, never the time of reading a saved copy. Price basis (adjusted
  close = total return where the provider defines it; close = price return) is chosen and
  shown per series.

**Both platforms: annualized figures need a price for every period** (`spacing.js`,
`spacing.py`). They count every return as one of 252 trading days, 52 weeks or 12 months.
- A series is *uneven* when it lacks more prices than closures explain (daily: over one closure
  and a day plus 8% of its weekdays; weekly and monthly: over 5% of its weeks or months, and two
  weeks more in mainland China and Tokyo), or when too many of its prices share a period with
  another (daily: over one plus 8%; weekly and monthly: over 5%). It gets no annualized return,
  volatility, Sharpe ratio or annualized alpha, and the reason is given with the dates.
- One gap (more than 4 weekdays in a row without a price, 7 in Shanghai, Shenzhen and Tokyo)
  in an otherwise complete series leaves them approximate.
- Total return, drawdown, correlation, beta and regression do not count periods and stay.
- Irregular returns are not rescaled by their length: that would put an assumption about the
  missing prices into the result.
- One kind of price per series: rows without the chosen kind (adjusted or plain) are left out,
  counted and dated. Plain closes stand in only when the period has no adjusted close at all.
  Two files of one ticker are never mixed across kinds, and an adjusted close is never shown
  as a plain one.

**Desktop (`Stock-Data-Dashboard-Tool/scripts/analytics.py`, v0.6.0).**
- The period is the start and end date entered: from the first price on or after the start (to
  measure from a year-end close, enter that day).
- Each ticker's returns are computed on its **own** price series, so another market's
  holiday no longer deletes its returns (previously the union of dates was used).
- The cumulative-return chart is built from prices, so its last point equals the total
  return in the metrics table.
- Weekly/monthly resampling keeps only **completed** periods, dated by the last trading
  day in the period. A week or month is complete when it is over today and in the data: its last
  weekday is within the days the prices are known to reach. They reach the day before the file's
  next price; without one, the end of the period selected when no more than a closure is missing
  before it, or else the day before the series' next price is due. A week or month that the end
  date (or the file) cuts short is left out and named in the log; its last price is not the close
  of that week or month. A period without any completed one is refused with the reason. The
  12-month charts of a daily run count completed months only, too.
- Rolling volatility: each point is the deviation of the ticker's *own* last 26 weekly or 12
  monthly returns (at least half of them), whatever dates the other tickers have.
- FX: Bank of Canada daily rates (or the ECB's, for all currencies of the comparison, when the
  Bank does not give them), applied as the latest fixing on or before each price
  date, at most 7 days old (`merge_asof`, backward); no back-fill, so no look-ahead. A
  series that cannot be converted is left out with a warning (previously it was kept in
  its native currency inside a "normalized" comparison).
- Correlation needs at least 3 shared observations and non-zero variance; regression
  against a constant benchmark returns a note instead of a fictitious beta.
- All figures of a ticker use the same prices (finite and above 0). "Data Completeness"
  compares their dates with the period selected, up to yesterday. A series starts late or stops
  early beyond one closure (4 weekdays, 7 in Shanghai, Shenzhen and Tokyo), plus 3 weekdays for
  weekly and 22 for monthly prices, as on the website. Gaps inside are counted by the rule
  above, in offline files too.
- CSV exports include Prices, Returns and Settings.

**Price files, both platforms.** Dates only as YYYY-MM-DD; prices only as unambiguous numbers
above 0, with a decimal point and a comma only as a thousands separator that cannot be read
otherwise (`"1,234.56"`, not `"12,50"` or `"1,234"`); the same for the desktop's exchange rates.
Anything else, a row with more cells than the header, a duplicate (ticker, date) row or two
currencies in one ticker is refused with its place. Empty prices are left out and counted.
Pence, cents and agorot are converted by the unit each row names. A decimal comma without
quotes that fills the next column (12 | 50) is recognised from the third price on; in a file
with fewer prices it cannot be told from two columns.

## 3. Monte Carlo Retirement Simulator (engine 2.0.1, web and desktop)

- Annual simple return r ~ Normal(μ, σ), independent each year. **μ is the arithmetic
  mean**; the typical (median) compound growth is shown as
  `exp(ln(1 + μ) − σ²/(2(1 + μ)²)) − 1` (≈ 6.33% for 7% / 12%).
- Saving years: `V = max(0, V(1 + r) + C)`, contributions at year-end growing by g.
- Retirement years: `V = V(1 + r) − W`, year-end withdrawals; `W` grows with inflation
  each year (so the pension is effectively indexed). Ruin when `V ≤ 0` (a plan ending at
  exactly $0 fails); the path then stays at 0. Anything above $0 is not ruin, however small it
  is beside the withdrawal. This is decided exactly: see "Zero, and what a number can hold".
- **Success** = paths that never fail ÷ all paths. It is shown with one decimal, and with two
  when one would read 100.0% although a path failed, or 0.0% although one survived.
- **Spending basis (new, opt-in):** *Retirement-year dollars* (default, unchanged): the
  first-year net withdrawal is `spending − pension`. *Today's dollars*:
  `(spending − pension) × (1 + i)^n`, n = years to retirement, computed by repeated
  multiplication (bit-identical in both engines). Base case: $42,000 today →
  **$88,097.84** in year 1 (the audit's figure of 88,094.70 was an arithmetic slip:
  42,000 × 1.025³⁰ = 88,097.838…).
- Percentiles P10–P90 per year with linear interpolation; real = nominal / (1 + i)^year
  (undefined at −100% inflation; n/a also where (1 + i)^year is too small for a number, e.g.
  −99% over 160 years). Initial withdrawal rate = first-year net withdrawal ÷ median portfolio
  at retirement, undefined (n/a, not 0%) when that median is $0 (the desktop's "Safe Withdrawal
  Rate" label was wrong).
- **Warnings (new, non-blocking, identical text):** volatility > 30%; P(r < −100%) ≥
  0.01% (Numerical Recipes erfc approximation, error < 1.2e-7), explaining that such a
  year is treated as a total loss; 0 < |μ| < 1 or 0 < σ < 1 (likely 0.07 typed for 7%);
  −100% inflation. Inputs are never capped.
- **Random numbers:** mulberry32 + Box–Muller (cosine branch), seeded; the desktop uses a
  vectorised port (`monte_carlo/rng.py`). Same seed and inputs give the same failed-path
  count, draw count and percentiles to ~1e-15 (libm differences in log/cos); tested on
  Node.js (V8) and CPython on Linux. Seeds s and s + 2·0x6D2B79F5 give overlapping
  streams (documented, not changed: hashing seeds would change published results).
- One number grammar for both apps (ASCII decimal with optional exponent; no hex, NaN,
  Infinity, underscores or non-ASCII digits); the audit's 18 parsing probes match.

**Zero, and what a number can hold.** Both engines calculate with binary numbers (IEEE doubles), in
which 100 × 1.1 × 1.1 − 121 leaves 3 × 10⁻¹⁴ instead of 0. No fixed allowance separates such
rounding from money:

- A share of the withdrawal is money once the withdrawal is large. With a billionth of it,
  1,000,000,000,500 less a withdrawal of 1,000,000,000,000 counted as $0 although $500 is left.
- It is no limit for rounding either, because the return of every later year multiplies what has
  gathered. Of 500 plans that spend exactly their return, whose balance therefore never changes,
  66 were reported ruined within 120 years.

So there is none, and `V ≤ 0` is decided in two steps:

1. Each path carries the most by which rounding can have moved its balance:
   `D = |1 + r| · D + 10⁻¹² · (the amounts of that year) + 10⁻³⁰⁰`. An operation is off by at most
   2⁻⁵³ (1.1 × 10⁻¹⁶) of its result. A year has about ten of them, and the last withdrawal has gone
   through up to 240 years of inflation, which makes at most 1.4 × 10⁻¹³. More is added for a pension
   that is nearly as large as the spending, and for amounts near the smallest number there is
   (5 × 10⁻³²⁴), which have hardly a digit. While `|V| > D`, V is on the same side of $0 as the exact
   balance.
2. Otherwise the path is worked out again without any rounding, in decimals as long as needed:
   the inputs as they are typed, and the same draws. That balance decides. Every plan has an exact
   answer in this way, so none is left as uncertain. A path is worked out like this once at most.

10⁻¹² is not an allowance. A larger share only has more balances worked out again and changes no
decision (tested with a million times as much).

What a number can hold sets these limits:

- **Amounts.** Below 10 trillion every cent is held with all its digits. Up to 2⁴⁶ (70.4 trillion)
  neighbouring numbers are less than a cent apart, so each cent still has its own. From there to
  the largest input (10¹⁵) they are 1.6 to 12.5 cents apart. An input that says more than its number
  holds is therefore kept as text (up to 400 digits): it decides as typed and is listed as typed in
  the exports. 999,999,999,999,999.99 less 999,999,999,999,999.98 leaves a cent.
- **Balances shown** (percentiles, charts, exports) stay binary numbers; the exact one replaces them
  only where it was needed. In the 500 plans above they were off by up to 0.01% where the return
  is over 30%, and by less than a millionth otherwise. Whether they are above $0 is exact all the same.
- **Draws.** The decision is exact for the draws of the run. Those of the two apps can differ in the
  last digit (see "Random numbers"), so a balance within about 10⁻¹⁵ of the withdrawal could in theory
  be decided differently on the page and on the desktop. No such path has been seen.

Checked in both engines against exact fractions (`test_monte_carlo_reference.py`): plans that end at,
just above and just below $0, at sizes from the smallest number to 10¹⁵.

## 4. CPI Web Scraper (desktop v0.4.0 and web app)

The web app (`assets/js/cpi/`) applies the same conventions and writes the same CSV,
byte for byte (`test_cpi_parity.py`); details in `CPI_DATA.md`.

- Monthly rows dated the first of each month from 1913-01; no interpolation or
  forward-fill. Daily FRED series (DFF, SP500, T10Y2Y) → value of the last day of the
  month; **the current, unfinished month is left blank** for these three columns (it was
  a mid-month value labelled month-end).
- **A month is final only once FRED has a value for its last expected day** (every calendar day
  for DFF, weekdays for SP500 and T10Y2Y). Until then the cell is blank ("Not final yet", or "Last
  day missing" when later days have values). A "." is no proof, and neither is time passing or a
  value of the next month. Only a US market holiday explains a missing last weekday (Good Friday,
  Memorial Day): the trading day before counts once a later value exists. The date is New York's, and one
  date is used for a whole download, so midnight in between changes nothing.
- The end month is clamped to the current month (no requests for future months).
- Writes **merge** into the raw sheet cell by cell: a downloaded value replaces, a blank keeps
  the stored value (FRED no longer returns S&P 500 months older than about ten years), and
  other months are kept. Only the three end-of-month columns of the unfinished month take the
  blank. Rows match by calendar month and columns by header; anything ambiguous is refused.
  "Replace all rows" is an explicit, confirmed option.
- The tool does not recalculate the model (Decision 004: recalculating in the automation
  session changed dynamic-array spills); the user recalculates in Excel (Ctrl+Alt+F9).
  The public `CPI.xlsx` ships without cached results and recalculates on open.
- Series identities (5 StatCan vectors, 13 FRED IDs) were verified against official
  metadata in the audit (Appendix F.3).

## 5. Files for a spreadsheet

Text that a spreadsheet would read as a formula gets an apostrophe before it. In a CSV file the
reader chooses the separator, so text is also marked inside, wherever a cell of its own could
start with a formula: after a comma, `;`, a tab or a line break, with or without quotes in
between (Excel's text import ends a row at a line break inside quotes). This holds for the Stock
and Rebalancer tools on both platforms and for the Monte Carlo web app; the two versions of the
rule are compared by `test_spreadsheet_text.py`. The CPI files hold only fixed headers, dates and
numbers. Numbers are never marked, and a holdings file keeps "+10" or "-5" as typed, so the app
reads its own file back. Checked in desktop Excel: opened directly, with `sep=;`, and by text
import split at comma, semicolon, tab and all three. Not covered: a space, `|` or another
character chosen by hand as the separator, and other spreadsheet programs were not tried.

## 6. Known limitations

- Exchange holidays are not modelled in price freshness (Rebalancer).
- Stock: the web app always uses log returns; the desktop offers simple or log returns
  (a setting). Their figures are comparable only on the same return type; each is pinned
  by its own reference tests.
- Monte Carlo: single asset, constant inflation, no taxes or fees, no pension start age.
- CPI: Excel recalculation and COM behaviour are verified only by mocks on Linux; the
  real-Excel regression is opt-in and Windows-only.
