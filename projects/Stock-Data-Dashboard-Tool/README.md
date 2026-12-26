# Stock Comparison & Analytics Tool

## What It Does
Stock Comparison & Analytics Tool v0.6.0 is a Python desktop app for comparing stocks,
ETFs and funds. It downloads historical prices from **your source list** — Yahoo Finance
with no key (first by default), then Alpha Vantage, Marketstack or Alpaca with **your own
key**, in the order you choose under **Sources…** — or loads them from your CSV files, can convert
every security into one common currency with official Bank of Canada rates, computes
performance and risk metrics, builds a correlation matrix, runs regression analytics,
shows charts in the window, and exports data plus visuals.

A separate browser version runs on the project page with nothing to install:
<https://elmatthe.github.io/projects/stock-data-dashboard-tool/>

## Features
- Multi-ticker comparison (stocks, ETFs, indexes, funds)
- Price history from your ordered source list (Yahoo Finance with no key; Alpha Vantage, Marketstack or Alpaca with your own key), or Offline CSV
- Currency normalization to USD/CAD/EUR/GBP with official Bank of Canada daily rates (ECB fallback)
- Dashboard metrics, correlation matrix and diversification summary
- Regression analytics (each vs benchmark, or pairwise)
- In-app chart viewer
- Exports to Excel/CSV with chart images

## Download
1. Go to <https://elmatthe.github.io/projects/stock-data-dashboard-tool/>.
2. Click **Download stock-data-dashboard-tool.zip**.
3. Extract it anywhere you can write to (Desktop, Documents). Don't run it from inside
   the ZIP preview. On Windows, keep the folder's full path at or below 140 characters.
   A network folder works too, more slowly.

You'll get a `Stock-Data-Dashboard-Tool` folder containing this README, the two setup
launchers, `config.toml`, `scripts/`, `test-files/` (offline sample data) and `files/`.

## Setup & run

One launcher does everything: it checks the folder's private Python environment,
repairs or installs only what is missing, proves it works, then opens the program.
Healthy later launches skip straight to opening the program; no downloads happen.

### Windows
1. Double-click **`Setup_and_Run-stock-data-dashboard-tool.bat`**.
2. Because the file was downloaded from the internet, Windows SmartScreen or your
   security software may flag it the first time. If you are unsure whether it is safe to
   run, or if this is a work computer, check with your IT department before continuing.
3. If no suitable Python (3.11–3.14) is found, it asks (Y/N) before installing Python 3.13
   **for your user account only** with `winget`. No administrator rights are needed and
   your PATH is not changed. The Microsoft Store `python.exe` placeholder is never used.
4. The Stock Comparison & Analytics Tool window opens. To run it again later, double-click the same file.

### macOS
1. Double-click **`Setup_and_Run-stock-data-dashboard-tool.command`**.
2. The first time, macOS may say it "cannot be opened". Open **System Settings → Privacy &
   Security** and click **Open Anyway** (on a work computer, check with IT first).
3. If no suitable Python with tkinter is found, it offers a numbered menu: install with
   Homebrew (`python@3.13` + `python-tk@3.13`), or open the python.org download page.
4. The Stock Comparison & Analytics Tool window opens. To run it again later, double-click the same file.

> If the `.command` file won't run, open Terminal, type `chmod +x ` (with a trailing
> space), drag the file onto the window, and press Enter.

### Repair, move and reset
- **Moved the folder or something broke?** Just run the launcher again. It checks every
  package, reinstalls those that are missing, damaged or at another version, and builds
  `.venv` again when that is not enough (the old one is kept until the new one works).
- **Start completely fresh:** delete the `.venv` folder and run the launcher.
- **Logs:** `files/test-logs/setup-and-run-latest.log` describes the last start: the setup
  steps, a setup error and the program's exit code. What the program itself reports stays in
  the setup window. Scratch files and the package cache stay in `files/temp/`.
- **Advanced options** (run from a terminal in this folder):
  `--venv-check` (report health, change nothing), `--repair-venv` (force a rebuild),
  `--setup-only` (set up without launching), `--launch-only` (launch only if already healthy).
  On Windows run e.g. `Setup_and_Run-stock-data-dashboard-tool.bat --venv-check`; on macOS
  `./Setup_and_Run-stock-data-dashboard-tool.command --venv-check`.

The full guide, including troubleshooting, is at <https://elmatthe.github.io/projects/stock-data-dashboard-guide/>.

## Data Sources
Choose **Market data (your source list)** as the data source. **Sources…** lists the
sources in the order they are tried (Move up / Move down, Alt+Up / Alt+Down, drag;
switch on or off); the order is saved in `files/runtime/market-data-settings.json`.
**Yahoo Finance** needs no key: prices come through the site's data gateway, are briefly
cached and may be delayed. Keys for the other sources go under **API keys…** (kept until
you close the program unless you tick *Remember*, which saves them in
`files/runtime/keys.json`); a new key joins the list below Yahoo Finance.
If the program cannot read this file or `market-data-settings.json`, it says so when it
starts and keeps the file as `keys.damaged-1.json` when you save a new key; correct it or
delete it.

For each ticker the first source that can give its history is used; a source whose
series would be coarser than your chosen frequency (Alpha Vantage's weekly closes for a
Daily analysis) is skipped with the reason. The log and the Settings sheet of the Excel
export record the source order and each series' source, with the sources tried or
skipped before it.

A source counts only if its prices cover the dates you selected (weekends, holidays and a
known listing date are not gaps). If they do not, the next source is asked; if none covers
the whole period, the series with the most prices is used, the log names the dates it covers, and **Data
Completeness** says `Partial: from …` instead of `Complete`. A period no source reaches is
refused with the reason. Prices are never filled in and two sources are never joined.

Annualized return, volatility, Sharpe ratio and rolling volatility assume a price for every
trading day, week or month. A series with more holes than holidays explain has none, with the
reason in the log and the warnings; one longer gap makes them approximate, which is said too.
The price of a day that was still trading when the source was asked is not used as its close.

| Source | Coverage | Daily history | Free plan |
|---|---|---|---|
| Yahoo Finance (no key) | US, Toronto, TSX Venture, Cboe Canada, London, Xetra, Paris, Amsterdam, SIX, Tokyo, Shanghai, Shenzhen, Hong Kong, ASX | close (split-adjusted) and adjusted close, up to 5 years | no key; requests one at a time and paused after any "slow down" answer |
| Alpha Vantage | US, Toronto, TSX Venture, London, Xetra, Shanghai/Shenzhen | latest ~100 sessions as traded, for periods that start within the last 135 days; older starts use weekly adjusted closes (skipped for a Daily analysis) | 25 requests per day |
| Marketstack | many exchanges (free-plan coverage outside the US is not stated by Marketstack) | close and adjusted close | 100 requests per month |
| Alpaca | US listings | raw and adjusted daily bars (IEX exchange on the free plan) | 200 calls per minute |

Every series is checked for its symbol, exchange and currency; the price basis actually
used is reported. The `yfinance` library is not used; no browser or local web server is
needed. Offline CSV mode reads files
from a folder you choose and works without internet access.

Expected combined CSV format:

```csv
Date,Ticker,Close,Adj Close,Currency
2024-01-02,AAPL,185.64,184.91,USD
```

One-file-per-ticker CSVs are also supported when the filename is the ticker.

The included Offline CSV sample is `test-files/sample_prices.csv`. In the window, choose
the `test-files/` folder, use `2024-01-02` through `2024-01-04` and set **Frequency** to
**Daily**: three days contain no completed month, so with Monthly (the default) there is nothing
to compare. They show that the tool works, not how a stock did; annualized figures of two
returns mean nothing. If the dates are set to a range the sample doesn't cover, Offline CSV mode
explains that the data does not overlap the selected range; switch **Data source** to Market
data (your source list) for recent data.

A weekly or monthly price is the last one of a week or month that is over, also in the data: if
the period you select (or your file) ends inside one, that week or month is left out and the log
says so.

Files are read exactly as written, or refused with the file, line, value and reason:

- **Dates** are `YYYY-MM-DD`. Any other form (`02/01/2024`, `2024/01/02`) is refused, because
  it can mean two different days.
- **Prices** are plain numbers greater than 0, with a decimal point. A thousands separator is
  accepted in quotes when it cannot mean anything else (`"1,234.56"`); `"1,234"` and `"12,50"`
  are refused.
- **Missing prices** (an empty cell or `N/A`) are left out, listed in the log, and shown as
  `Partial: 3 prices missing` in Data Completeness.
- **Currency** is a 3-letter code. `GBp`/`GBX` (pence), `ZAc` and `ILA` are converted to pounds,
  rand and shekels, row by row if a file mixes them with the main unit. Two currencies in one
  ticker are refused. A priced row without a currency takes the ticker's own (the log counts
  them), except beside pounds, pence, rand, cents, shekels or agorot, where its unit would be a
  guess: that is refused.
- One row per ticker and date. In a file with several tickers every row names its ticker. Header
  names may be in any case; a `Date` column is required.

## Visual Outputs
- Indexed price chart: normalizes each security to 100 at the first valid date.
- Cumulative return chart: shows compounded return over the selected period.
- Correlation heatmap: shows pairwise return correlations with numeric labels.
- Risk/return scatterplot: compares annualized return against annualized volatility.
- Drawdown chart: shows each security's decline from prior highs.
- Rolling volatility and rolling correlation charts.
- Regression scatterplot: shows selected Y-vs-X return regression with fitted line.

## Exporting Results
Use the **Export folder** field to choose where results are saved. The app creates the
folder if it does not exist and writes:

- An Excel workbook with data sheets (Dashboard Metrics, Correlation Matrix, Regression
  Results, Warnings) and a `Charts` sheet containing the chart images.
- A CSV folder with dashboard metrics, correlation matrix, regression results and warnings.
  An apostrophe in a text there marks a place where a spreadsheet could otherwise start a formula.
- An image folder with JPG copies of the charts.

Chart images are also generated in `files/plots/`, with copies of the main visuals in
`files/website-assets/`.

## Currency Notes
By default the analytics compute returns and correlations in each security's listing
currency, and the app warns when multiple listing currencies are detected.

Use **Normalize to currency** to convert every security into USD, CAD, EUR or GBP before
any metrics or charts are computed, so cross-currency comparisons reflect true performance
instead of FX drift. **Off (native listing currency)** is the default.

- FX rates are official Bank of Canada daily averages, derived through CAD. When the Bank of
  Canada cannot answer, or does not publish one of the currencies, the European Central Bank's
  euro reference rates are used for all of them instead (the log names the source of each
  currency's rates). Each price uses the latest fixing on or before its date, at most 7 days
  old; nothing is back-filled (no look-ahead). Prices are converted first, then returns are
  derived.
- Securities already in the target currency are left unchanged.
- A security that cannot be converted (unknown currency, no fixing) is left out of the
  normalized comparison with a clear message; it is never mixed in unconverted.
- **Offline CSV mode** uses `test-files/fx_rates.csv` (columns `Date,Pair,Rate`, where
  `Pair` is `<FROM><TO>` and `Rate` is target units per native unit). A rate that is 0,
  negative or not a number stops the run; an empty rate uses the latest earlier one, at most
  7 days old.

## Outputs
The dashboard shows total return, annualized return, annualized volatility, Sharpe ratio,
max drawdown, observations, completeness (against the dates you selected) and currency. The app also produces a
correlation matrix, diversification summary, regression table, PNG plots and Excel/CSV
exports.

## Limitations
- Free provider plans have small request allowances (see above); the window shows how many
  requests this computer sent. Your provider counts every use of the key.
- Each ticker's returns are computed on its own price series, so exchange holidays elsewhere
  do not remove its returns. Correlation, beta and regression pair only returns over the same
  interval (the same previous and current date; the same weeks or months for weekly or monthly
  prices), at least 3 of them: a return across one market's holiday is not paired with
  another market's one-day return.
- In Log returns mode, Sharpe ratio and alpha subtract the continuously compounded
  risk-free rate, ln(1 + rate); alpha is per period, not annualized.
- Weekly and monthly bars are dated by their last trading day; the period still trading is
  left out.
- The browser version on the project page shares this tool's purpose and providers but not
  its code: it always uses log returns and has an offline demo.
- The app does not save comparison profiles; export results when you want to keep them.

## Project Structure
```text
Stock-Data-Dashboard-Tool/
  README.md                                   <- this file
  Setup_and_Run-stock-data-dashboard-tool.bat      <- Windows setup + launcher
  Setup_and_Run-stock-data-dashboard-tool.command  <- macOS setup + launcher
  config.toml                                 <- supported Python range + entry point
  scripts/
    bootstrap.py       <- assess / repair / prove / launch logic used by the launchers
    main.py            <- the tkinter window
    data_sources.py    <- provider-key and Offline CSV sources, Bank of Canada FX
    analytics.py       <- metrics, correlation, regression
    plots.py           <- charts
    exports.py         <- Excel / CSV / image export
    config.py          <- defaults
    requirements.txt   <- pinned dependencies
  test-files/          <- offline sample prices and FX rates
  files/               <- exports, plots, and (after first run) setup logs and state
```

The source repository also contains `files/tests/` (pytest suite) and `md-instructions/`
(briefing, changelog and handoff notes); they are not part of the user download.

## Disclaimer
This tool is for education and analysis only. It is not investment advice.
