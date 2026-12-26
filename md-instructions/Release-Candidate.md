# Release candidate: what would be published, what was checked, and how to publish it

State on 2026-12-26 (P04-A). **Nothing here is published.** No merge, release or deployment has been made. Publishing
needs three things first: planning's acceptance of this candidate, the owner's acceptance (section 5), and an explicit
go-ahead. UI/UX work has not started.

| Accepted by planning | |
|---|---|
| P00 | Accepted |
| P01, P01-R1, P02, P02-R1, P03, P03-R1 | Accepted, qualified pass |
| Progress | 85% of the weighted plan |
| Audit findings | 83 of 91 (HIGH 3 of 3, MEDIUM 19 of 22, LOW 61 of 66). The other eight are deferred on purpose: section 6 |
| P04 | Pending, until publication and closeout are approved |

Each result below says who stands behind it:

- **P**: planning checked it independently, in its review of P03-R1.
- **A**: reported by the agent (Claude Code on HOME-PC, Windows 11), 2026-12-26.
- **O**: only the owner can check it.
- **Not done**: nobody has.

## 1. The candidate

| Part | Branch | Revision |
|---|---|---|
| CPI program | `elmatthe/CPI-Webscraper`, `fix/pre-ui-cpi-data-integrity` | `93a6aaa1c47d2281e9954ebef928535371144823` |
| Website and the other three programs | `elmatthe/elmatthe.github.io`, `fix/pre-ui-functional-remediation` | the head that planning accepts; the P04-A report names it (a file cannot hold its own commit) |
| In production today | `main` of both | CPI `ce77f5d2187cac793c9e407e56c6309a34548b08`, website `41cc0eb33b29a399a90f806739831d483764d508` |

Since the accepted P03-R1 (`b10db26`, CPI `15c7727`) no page, program, figure, download, provider, gateway or site
setting has changed. What has: the CPI repository tracks a sanitized `config.example.toml` instead of `config.toml`
(its Decisions #014), its check before a commit is stricter, and its tests run in a new clone; the copy of those files
here; and these documents.

**Downloads.** Three are byte for byte the accepted P03-R1 files. The Stock program was rebuilt in P04-B: one line of its
`scripts/requirements.txt` changed, Pillow 13.0.0 instead of 12.2.0. (A)

| File | Bytes | SHA-256 | Git blob |
|---|---|---|---|
| `cpi-web-scraper.zip` | 230,633 | `29d11c5c9be7d120bc8ead629242e95d36f98f129a51cec888d6cc1a8401211a` | `bee5458918f22cd5c7a809aabe279ebda5130b7a` |
| `monte-carlo-retirement-simulator.zip` | 48,146 | `b4fdbc9ea07f0844b32b7e382e7a263abfb2eb68151aac80eaf509956b10cbd9` | `6f14328c8b590b2da87c42e9a074ef78920905ea` |
| `portfolio-rebalancer.zip` | 131,748 | `2009baf3402eb70be18b32584f47486ce0dc51fae2a06c4693e2471b3f632bf3` | `a1e037af552bc5a18c2fe8a662b12a0f79fce4c4` |
| `stock-data-dashboard-tool.zip` | 135,999 | `d1be8bd8569bbe03e6fdd2a7ec776c36c916e2a66e994d4b6822e1c67905544b` | `55918a3861fd4aa8487f3bc3e703216780fcbf43` |

To get exactly these files before publication, put the file name at the end of this address. It names a fixed commit, so
its content cannot change:
`https://github.com/elmatthe/elmatthe.github.io/raw/b10db269821c3b76931b1d6cf8e4b17e50981eff/projects/`

## 2. What was checked

| Area | Result | By |
|---|---|---|
| Automated tests on this machine | JavaScript 527, shared Python 652, Stock 318, Rebalancer 57, Monte Carlo 70, CPI 306 passed; none failed. CPI skips 7 tests that need real Excel; they are in section 3 | A |
| The pages in a browser, all outside services simulated | 11 suites, 941 checks, none failed, on the strict Jekyll build | A |
| Is our own build of the site what GitHub publishes? Tried with today's published commit | yes, all 85 files: 57 byte for byte, the scripts and ZIPs among them; 28 differ only by the site's address and compressed CSS, which GitHub adds | A |
| GitHub CI on the accepted P03-R1 commit | [7 of 7 jobs](https://github.com/elmatthe/elmatthe.github.io/actions/runs/51928768583) | P |
| GitHub CI on this commit | in the P04-A report | A |
| The reproductions accepted in P01 to P03-R1, run again on the packaged programs | 15 of 15 as accepted. In one of them only the wording of a message differs, as changed in P03 | A |
| Monte Carlo and official-rate tests, run by planning itself | 35 of 35. In page and packaged program: both P03-R1 cases, 100 plans that end at exactly $0, one cent left at the largest amount: all right | P |
| Official rates saved by today's published version are not used after the update | right day on first load, new copies reused | P, A |
| Update and return in one browser: published, candidate, published, candidate | 25 of 25: remembered keys and the source order stay, the sample holdings give the same plan in both versions, old rates are never used | A |
| CPI `scripts/verify.py`, in its repository and in the copy here | every gate passes; ten faults, put in one at a time, are each reported, among them a key that is only staged | A |
| CPI start with every kind of configuration file | 21 of 21: missing, blank, existing, five damaged kinds, an older key taken over; the key is never printed and no file is overwritten | A |
| Copies in step | 29 of the 30 CPI files are those of its repository, the other is the public workbook; shared package, launchers and the four ZIPs equal a fresh build | A |
| Pinned packages of the four programs and the chart library, asked at a public database of security notices | one to raise later: Pillow in the Stock program (section 6) | A |
| Contents of the ZIPs | only tracked files; no key, private workbook, report or environment; the sizes on the pages are right | A |
| The commands of sections 7 and 8, taken from this file and run against throwaway repositories, with stand-ins for GitHub and the published site | all seven cases end as they should: publication and the way back, at once and after the closeout; the CPI check in a new clone; and four mistakes that have to stop it (a moved `main`, a failing job, a late push, a wrong download) | A |
| Independent review of the first draft of this file and of the CPI change (Codex, public files only) | ten points, corrected or answered (Decisions) | A |

The figures covered by these tests: budgets in whole and fractional shares, overselling, funding warnings, typed and
official rates, source order and fallback, consent to older prices, coverage of price history, currencies and units,
finished sessions, weeks and months, horizons and YTD, annualized figures, correlation, beta and rolling volatility,
seeded simulations, ruin, undefined figures, and the 19 CPI columns with what a merge must keep. This is not a claim that
every figure is right in every case; section 6 lists what is known to be open.

## 3. On real machines

**Windows 11, from the four ZIPs above, extracted by Windows itself (A)**

| | Monte Carlo | Rebalancer | Stock | CPI |
|---|---|---|---|---|
| First start, until the window is there | 24 s | 10 s | 44 s | 19 s |
| Second start | 3 s | 2 s | 3 s | 2 s |
| Closing | exit code 0, nothing left running | same | same | same |
| Program ends with an error | the launcher says so and returns the code; the next start works | same | same | same |

- With the real mouse and keyboard: 27 of 27 workflows, among them wrong input, exports, and settings, source order and
  remembered keys after a restart. A key that was removed is gone.
- The packaged Monte Carlo is the corrected one: with 1,000,000,000,000 withdrawn, $500 or $1 left is success and $0
  is not, in the window, the workbook and the CSV file.
- **Real Excel (16.0), throwaway copies only.** The preservation test passes on a copy of the original workbook and on
  the public one, 10 of 10 each; both originals are unchanged. Exports of the other three programs open and hold the same
  figures, 41 of 41. New: a macro-enabled file (`.xlsm`) and the 1904 date system, 19 of 19.
  One first attempt was refused with "Excel did not accept the request" and changed nothing; the next one worked.
- **Display scaling**, simulated inside the programs; the PC's own setting was not touched. At 100% everything fits. At
  125% and 150% some controls are outside the window or a dialog (section 6). The published versions are the same.
- **Network folder:** only this PC's own share, in P03. No other computer's share was available.

**macOS: not done.** No session on the Mac could be reached from this one, asked several times on 2026-12-26. The
programs have never been run on a Mac in this work. What is known without one (A): on Linux, CI runs the tests of the three
programs, and the Mac launcher with a small stand-in program; and the package index has every pinned package for Macs,
Apple and Intel, from macOS 12 on, for Python 3.11 to 3.14. That is no replacement: part C of the checklist is the test.

## 4. Live sources

No live source, key or production gateway was used in P04-A. These checks need consent: the owner makes them, or the
agent after an explicit yes. The owner types a key into the program or the page, never into a chat.

| Source | Before publication | After publication | Requests | It is right when |
|---|---|---|---|---|
| Yahoo Finance, through the site's gateway | desktop Rebalancer: VEQT.TO and XIU.TO in B4, AAPL in D1 | Rebalancer page: type AAPL and VEQT.TO; then Stock, *Snapshot* of VEQT.TO | 3 quotes; then 3 quotes and 1 history | each price says "Yahoo Finance", in USD and CAD, and is near what another site shows |
| Bank of Canada | desktop Rebalancer with AAPL: *Exchange rates* | Rebalancer page with AAPL: *Exchange rates* | 1 | the rate of USD in CAD says "Bank of Canada" and its last business day, and equals the rate on its website |
| European Central Bank (optional) | Rebalancer page with `bankofcanada.ca` blocked in the browser's developer tools: load it again, type AAPL with a price of your own, *Exchange rates* | same | 1 | the rate says "European Central Bank" and is within 1% of the other |
| Statistics Canada | CPI page, 2023-11 to 2024-02, no key | same | 1 | column B: 158.8, 158.3, 158.3, 158.8 |
| FRED, through the CPI gateway | not possible: it answers the real site only | CPI page with your own key, same months | 13 | column G: 307.051, 306.746, 308.417, 310.326 |
| FRED, directly | desktop CPI program: part E | same | 13, and 5 to Statistics Canada | same values |
| Alpha Vantage, Marketstack, Finnhub; Alpaca on the desktop | optional, one ticker each, with your own key | same | 1 each | a price with that source's name |

The numbers of requests were counted with simulated services (A). Those to Yahoo Finance stay below the limit that the
market-data gateway's README sets for its own live test: seven quotes and one history. Make each check once. Stop at the
first answer that says "slow down" or "blocked".

The order stays Yahoo Finance, Alpha Vantage, Marketstack, Finnhub, Alpaca (desktop only). Massive/Polygon stays off.

## 5. Owner's checklist

About an hour and a half for all of it. Every box is yours to tick; no automated result ticks one. If something does not
match, note what you saw and stop there. "(live)" marks what asks a real service.

### A. Website candidate (15 minutes, on HOME-PC)

The candidate pages run on your PC only. The agent's report says which file to double-click; then use the links on the
start page it opens. Beside it are two files with made-up prices: `prices-for-check.csv` (one row for each weekday until
yesterday, in CAD: UPTEN costs 100, and 110 in the last 180 days; DOWNQUARTER costs 200, and 150 in the last 90) and
`broken-prices.csv` (the price `"12,50"` on line 3). The agent went through A1 to A8, B3 to B5 and D1 as they are written
here, with simulated sources.

- [ ] **A1.** The Projects page and the four tools open. The downloads say 47, 225, 129 and 133 KB.
- [ ] **A2.** *Monte Carlo:* leave every value, type seed `2026`, run. You get **94.9%**, $1,801,430 at retirement, a final
      median of $5,000,296 and 51 failed of 1,000. *Download CSV* has the same figures.
- [ ] **A3.** *Monte Carlo:* volatility `-5` is refused with the reason, and the field is marked.
- [ ] **A4.** *Rebalancer:* two holdings, `VEQT.TO` and `XIU.TO`, 10 shares and 50% each, your own prices 100 and 300, mode
      Rebalance. The plan buys 10 VEQT.TO and sells 3.3333 XIU.TO, C$1,000 each. The Excel and CSV downloads agree.
- [ ] **A5.** *Rebalancer:* move Yahoo Finance down one place and reload the page. The order stays. Move it back.
- [ ] **A6.** *Stock:* "Your CSV files" with `prices-for-check.csv`, 1Y. UPTEN is +10.00%; DOWNQUARTER is -25.00% with a
      drawdown of -25.00%. The workbook downloads and opens.
- [ ] **A7.** *Stock:* `broken-prices.csv` is refused, and the message names line 3.
- [ ] **A8.** *CPI:* date range 2023-11 to 2024-02 without a key (live). Column B is 158.8, 158.3, 158.3, 158.8; the US
      columns stay empty.

### B. Windows programs (30 minutes)

- [ ] **B1.** Download the four ZIPs in your browser from the address in section 1. In PowerShell, `Get-FileHash <file>`
      gives the SHA-256 of the table for each (in capital letters).
- [ ] **B2.** Extract each ZIP into a new folder and double-click `Setup_and_Run-…bat`. Windows may warn about a downloaded
      file: *More info*, *Run anyway*, only if B1 was right. The window opens within about a minute.
- [ ] **B3.** *Monte Carlo:* portfolio 150000, contribution 10000, 30 years to retirement, spending 60000, pension 18000,
      seed 2026, the rest as it is, and a new `.xlsx` name. The window says 94.9% (51 of 1,000 failed) and $1,801,430
      at retirement. The workbook opens and has the final median too: 5,000,296.
- [ ] **B4.** *Rebalancer:* the holdings of A4. As you type, each gets a price from Yahoo Finance (live). Put your own prices,
      100 and 300, in their place with *My price*: the plan has the trades of A4. *Export Excel*. Under *Sources*, move Yahoo
      Finance down one place, close the program and start it again: the order is kept. Move it back.
- [ ] **B5.** *Stock:* data source Offline CSV, offline folder `test-files`, 2024-01-02 to 2024-01-04, Daily. Total Return is
      0.010000 for AAPL, 0.040000 for MSFT and 0.008333 for XIU.TO. (Annualized figures of two days mean nothing.)
      *Export Results*. In Excel, widen the Date column: it shows ######## at first.
- [ ] **B6.** Each program starts again within a few seconds. Closing it closes its black window too; the one of CPI waits
      for a key.
- [ ] **B7.** If your display is set to 125% or 150%: maximise the Stock, Rebalancer and Monte Carlo windows, then every
      button of these windows is there. The *API keys* dialog of the Rebalancer stays taller than the screen (section 6).

### C. macOS programs (30 minutes, on the Mac; not for CPI)

- [ ] **C1.** Download the three ZIPs in the browser. Safari unpacks them by itself unless *Settings > General > Open "safe"
      files after downloading* is off; the check needs the ZIP. `shasum -a 256 <file>` in Terminal gives the SHA-256 of
      the table.
- [ ] **C2.** Unpack in Finder and double-click `Setup_and_Run-…command`. If macOS blocks it: *System Settings > Privacy &
      Security > Open Anyway*, once for each program.
- [ ] **C3.** Without Python 3.11 to 3.14 it offers Homebrew or python.org and waits for your choice. Then it sets itself up
      and the window opens. Note your macOS version and the Python version that it names.
- [ ] **C4.** B3, B4 and B5 give the same results here, and the exported files open.
- [ ] **C5.** Quit and start again: within a few seconds, without setting up again, with the source order kept.
      (The Terminal window may stay open. That is a setting of Terminal.) After closing, `pgrep -fl scripts/main.py` in
      Terminal prints nothing.
- [ ] **C6.** Copy one `.command` file alone to the Desktop and double-click it. It says that `scripts/bootstrap.py` is missing
      and to extract the whole ZIP again. Delete the copy.
- [ ] **C7.** If anything fails, keep the whole text of the Terminal window. The last lines say what to do and name a log.

### D. Live prices and rates (10 minutes)

- [ ] **D1.** In the desktop Rebalancer, remove the holdings and type `AAPL`: its price says "Yahoo Finance", in USD.
      *Exchange rates* shows USD in CAD with "Bank of Canada" and its last business day, as on the Bank's website (live).
- [ ] **D2.** Optional: the European Central Bank row of section 4, and one ticker for each key of your own (live).

### E. CPI and your workbook (10 minutes; your own FRED key)

- [ ] **E1.** Copy your workbook to a new folder. **Only ever choose the copy.** In the copy, type 1 over the value of
      2024-01 in column B of the sheet `CPI_Downloader`, save it and close it.
- [ ] **E2.** Start the CPI program from the ZIP. Choose the copy and the date range 2023-11 to 2024-02, type your key,
      *Download & Write to Excel* (live). If it says that Excel did not accept the request, nothing was changed: try again.
- [ ] **E3.** The rows of those months show 158.8, 158.3, 158.3, 158.8 in column B and 307.051, 306.746, 308.417, 310.326 in
      column G: the 1 is gone. The seasonally adjusted columns may differ a little from before: the agencies revise them.
- [ ] **E4.** Every other month, your own notes, formulas, formats and charts are as before. Ctrl+Alt+F9 recalculates the
      model.
- [ ] **E5.** After a download with *Remember* ticked, the key is there at the next start. After a download without the tick, it
      is gone at the next start (live).
- [ ] **E6.** Before you update your own copy of the CPI repository: copy its `config.toml` to another folder first, and follow
      Decisions #014 there.

### F. After publication (15 minutes)

- [ ] **F1.** Ten minutes after the site was built, download the four ZIPs from the project pages. The SHA-256 values are
      those of section 1.
- [ ] **F2.** A2 and A6 give the same results on `https://elmatthe.github.io`.
- [ ] **F3.** Section 4, "After publication": Yahoo Finance, Bank of Canada, and CPI with your own key (live).
- [ ] **F4.** A browser that used the site before still has its source order and remembered keys.

## 6. What stays open

None of these stops the release in the agent's judgement. Planning and the owner decide.

**Deferred findings, unchanged.** Their criteria are in `Open-Acceptance-Criteria.md`.

| Where | Findings |
|---|---|
| UI/UX redesign | WEB-02, WRB-02, WRB-04 (MEDIUM); WRB-07, WRB-08 (LOW); and the "Price files" field of the Stock page on small phones, which is not one of the 91 |
| Gateway maintenance | GW-01, GW-02, GWC-02 (LOW) |

**Seen during this work and left as it is.** The published version does the same in every case.

| What | Kind |
|---|---|
| The Date column of Stock's workbook shows ######## until it is widened. The dates are right | later UI improvement |
| Half cents are shown rounded up on the page and to the even cent on the desktop. The amounts are the same | documented limitation |
| A folder named exactly like a variable, such as `%TEMP%`, cannot be started by Windows' command processor | documented limitation |
| At 150% scaling, *Fetch & Analyze* and *Export* of Stock and some buttons of the Rebalancer and Monte Carlo are outside the window until it is maximised. In the Rebalancer's API-keys dialog, *Forget all keys* cannot be reached at 125%, nor the Alpaca fields at 150%, on a 1080-line screen (LOW) | later UI improvement. Proposed criterion: at 100, 125 and 150% on 1920 x 1080, every control of every window and dialog can be reached |
| The Stock program pins Pillow 12.2.0. Security notices published for it are fixed in 13.0.0, which Monte Carlo already uses. They are about hostile image files and unusual calls; this program opens only the charts that it has just drawn (LOW) | later maintenance. Proposed: raise the pin when that ZIP is next rebuilt. The other pinned packages and the chart library have no notice that has a fix |

**Limits of what is known.**

| Subject | Limit |
|---|---|
| Platforms | macOS: never run, although the pages offer three programs for it, as they do today. Windows 11 only, one PC, one display setting. A share on another computer: not tried. Windows' and macOS' warnings about downloaded files: not seen |
| Live sources | The programs have not been tried with any since 2026-11-24. Free sources can change, slow down or stop; the programs then say so |
| Spreadsheets | Exports were opened in desktop Excel only. In CSV files, text cannot start a formula when they are split at commas, semicolons, tabs or line breaks; another separator chosen by hand is not covered |
| CPI workbooks | `.xlsx`, `.xlsm` and the 1904 date system work in real Excel. A file with VBA code was not tried: Excel saves it itself, with macros off |
| Exchange closures | The scheduled holidays of New York and Toronto are known. An unscheduled closure or another exchange's holiday marks a figure as unconfirmed; it does not change it |
| Large and small numbers | The Rebalancer refuses amounts of 10 trillion or more. Monte Carlo holds every cent up to about 70 trillion. Page and desktop can differ in the last digit of a random draw |
| First visit after the update | Exchange rates saved by the old version are not used, so the Rebalancer page asks a central bank once. If none answers, there are no rates until one does or you type one |
| First ten minutes after publication | A browser that holds old files of the site may mix them with new ones, and a page may not start. Reloading later cures it |
| Version numbers | The programs keep those of the published ones (1.2.0, 0.4.0, 1.4.0, 0.6.0). Size and SHA-256 tell them apart |
| Date on the pages | They would still say "Updated Nov 3" or "Nov 4, 2026". Proposed: set it in the closeout |

## 7. How to publish, in this order

Not to be started without the go-ahead. **Merging into the website's `main` is publishing:** GitHub builds the site from it by
itself, and there is no step between. So everything is checked before that merge. GitHub enforces none of it: neither
`main` is protected. No tag, GitHub release, gateway deployment or forced push is part of this.

The commands are for Git Bash, with `gh` signed in, all in one window and one new folder. Every block ends at the first
thing that is not as expected; then stop there too. Write down each commit that is printed.

1. **Planning accepts** both revisions of section 1.
2. **The owner accepts**: section 5, A to E, or says in writing which open points are accepted without a test.
3. **Freeze.** From here no commit goes to either branch.
   ```bash
   mkdir publish && cd publish
   CPI=93a6aaa1c47d2281e9954ebef928535371144823; CPI_WAS=ce77f5d2187cac793c9e407e56c6309a34548b08
   WEB=PASTE-THE-ACCEPTED-WEBSITE-COMMIT;        WEB_WAS=41cc0eb33b29a399a90f806739831d483764d508
   same() { if [ "$1" = "$2" ]; then echo "OK    $3"; else echo "STOP  $3: is '$1', should be '$2'"; return 1; fi; }
   tree() { git -C "$1" rev-parse "$2^{tree}"; }
   git clone -q https://github.com/elmatthe/CPI-Webscraper cpi && git clone -q https://github.com/elmatthe/elmatthe.github.io web &&
   same "$(git -C cpi rev-parse origin/main)" $CPI_WAS "CPI main has not moved" &&
   same "$(git -C cpi rev-parse origin/fix/pre-ui-cpi-data-integrity)" $CPI "CPI candidate" &&
   same "$(git -C web rev-parse origin/main)" $WEB_WAS "website main has not moved" &&
   same "$(git -C web rev-parse origin/fix/pre-ui-functional-remediation)" $WEB "website candidate"
   ```
4. **Verify the CPI candidate** in this new clone. The last line is `[verify] PASS`.
   ```bash
   git -C cpi switch -q --detach $CPI && ./cpi/Setup_and_Run-cpi-webscraper.bat --check-only &&
   cpi/.venv/Scripts/python -m pip install -q -r cpi/files/tests/requirements.txt && cpi/.venv/Scripts/python cpi/scripts/verify.py
   ```
5. **Merge CPI first.** The website's copy names its source, so the source has to be there. Nothing is published by this.
   ```bash
   PR=$(gh pr create -R elmatthe/CPI-Webscraper --base main --head fix/pre-ui-cpi-data-integrity --title "CPI Web Scraper 0.4.0" --body "See md-instructions/Changelog.md") && echo "$PR" && sleep 20 &&
   git -C cpi fetch -q origin "pull/${PR##*/}/merge" &&
   same "$(tree cpi FETCH_HEAD)" "$(tree cpi $CPI)" "GitHub's trial merge is the candidate" &&
   gh pr merge "$PR" --merge --match-head-commit $CPI &&
   git -C cpi fetch -q origin && CPI_MERGE=$(git -C cpi rev-parse origin/main) &&
   same "$(tree cpi $CPI_MERGE)" "$(tree cpi $CPI)" "CPI main is the candidate" && echo "CPI_MERGE=$CPI_MERGE"
   ```
6. **Merge the website.** The seven jobs take 7 to 15 minutes. The merge is the publication.
   ```bash
   PR=$(gh pr create -R elmatthe/elmatthe.github.io --base main --head fix/pre-ui-functional-remediation --title "Correct figures, and setup that repairs itself" --body "See _tools/RELEASE_NOTES.md") && echo "$PR" && sleep 60 &&
   gh pr checks "$PR" --watch --fail-fast &&
   same "$(gh pr checks "$PR" --json state --jq '[.[] | select(.state == "SUCCESS")] | length')" 7 "jobs that passed" &&
   git -C web fetch -q origin "pull/${PR##*/}/merge" &&
   same "$(tree web FETCH_HEAD)" "$(tree web $WEB)" "GitHub's trial merge is the candidate" &&
   gh pr merge "$PR" --merge --match-head-commit $WEB &&
   git -C web fetch -q origin && WEB_MERGE=$(git -C web rev-parse origin/main) &&
   same "$(tree web $WEB_MERGE)" "$(tree web $WEB)" "website main is the candidate" && echo "WEB_MERGE=$WEB_MERGE"
   ```
7. **Wait for the deployment** of exactly this commit. The last ones took about half a minute.
   ```bash
   for i in $(seq 40); do BUILD=$(gh api repos/elmatthe/elmatthe.github.io/pages/builds/latest --jq '.status + " " + .commit'); [ "$BUILD" = "built $WEB_MERGE" ] && break; sleep 15; done
   same "$BUILD" "built $WEB_MERGE" "the published site"
   ```
8. **Download the four published ZIPs**, ten minutes later: that long, old copies may still be served.
   ```bash
   rm -rf published && mkdir published && for f in cpi-web-scraper monte-carlo-retirement-simulator portfolio-rebalancer stock-data-dashboard-tool; do curl -fsS -o published/$f.zip https://elmatthe.github.io/projects/$f.zip || echo "STOP  $f"; done
   ```
9. **Compare them** with section 1: four times `OK`, and the four sizes.
   ```bash
   wc -c published/*.zip
   printf '%s\n' \
     '29d11c5c9be7d120bc8ead629242e95d36f98f129a51cec888d6cc1a8401211a  cpi-web-scraper.zip' \
     'b4fdbc9ea07f0844b32b7e382e7a263abfb2eb68151aac80eaf509956b10cbd9  monte-carlo-retirement-simulator.zip' \
     '2009baf3402eb70be18b32584f47486ce0dc51fae2a06c4693e2471b3f632bf3  portfolio-rebalancer.zip' \
     '6d167e9595bd1383d7f6444b7055272fbf7da2164c64c9ef9c56e5d8fed35401  stock-data-dashboard-tool.zip' | (cd published && sha256sum -c -)
   ```
10. **Check the pages.** Every published file equals the build that was tested, apart from the site's address and
    compressed CSS (the agent has a script for it). Then the four tools live: F1, F2 and F4, and no error in the
    browser's console.
11. **Live workflows**, with consent: F3.
12. **The gateways are unchanged.** One look at each, with consent:
    `curl -fsS https://market-data-gateway.elmatthe.workers.dev/v1/health` says status `ok`, version 1.3.0,
    `keyless.enabled` true and `upstream.state` `ok`; `curl -fsS https://cpi-data-gateway.elmatthe.workers.dev/v1/health`
    says status `ok`. In the Cloudflare dashboard, which only the owner sees, the active versions are still `81fb581e…`
    and `a9d5162e…`.
13. **Closeout**, CPI first again, as pull requests of their own with the same checks as steps 5 and 6, because the website's
    publishes too: the release date replaces "candidate, not released" in the release notes and "Unreleased" in the CPI
    changelog, `_tools/README.md` names CPI `main`, the pages get their date, Handoff and the private tracker are
    completed. The four ZIPs do not change; step 9 is repeated. Note the merge commit too.
14. **100%** only after planning's final approval.

## 8. How to go back

**When:** a download differs from section 1 after half an hour; a page does not start ten minutes after publication; F2 or F3
gives another result; or anything touches a user's workbook or key wrongly.

Going back adds a commit; no history is rewritten. The commands use the names and the folder of section 7. A revert is a
commit, and HOME-PC has no Git identity, so first:

```bash
export GIT_AUTHOR_NAME=Claude GIT_AUTHOR_EMAIL=noreply@anthropic.com GIT_COMMITTER_NAME=Claude GIT_COMMITTER_EMAIL=noreply@anthropic.com
```

- **The site does not build.** GitHub keeps showing the old one. Correct it or go back, without hurry.
- **Website.** A few minutes, and up to ten more until every browser has it.
  ```bash
  git -C web fetch -q origin && git -C web switch -q -c rollback/website origin/main &&
  git -C web revert -m 1 --no-edit $WEB_MERGE &&
  same "$(tree web HEAD)" "$(tree web $WEB_WAS)" "the site as it was" &&
  git -C web push -q origin rollback/website &&
  gh pr create -R elmatthe/elmatthe.github.io --base main --head rollback/website --title "Back to the site of 2026-11-24" --body "Reverts $WEB_MERGE"
  ```
  Merge that pull request, set `WEB_MERGE` to its merge commit, and do steps 7 to 9 again. The files are then the old ones:

  | File | Bytes | SHA-256 |
  |---|---|---|
  | `cpi-web-scraper.zip` | 222,453 | `74e4a5de668c949fe165c321f7e146cf72c9ef0add2ad3e07bad36cf04b977bd` |
  | `monte-carlo-retirement-simulator.zip` | 42,624 | `5b190286a0c9f6aa39fb0f0f71527326e3c789f6ae60920e21bc1e9a1a14397c` |
  | `portfolio-rebalancer.zip` | 106,428 | `cb2b64193826c6f0cb21f273a3b7dce5c027a8c9d307cc810bd5f335557c8b67` |
  | `stock-data-dashboard-tool.zip` | 109,622 | `030f08e15d3480a7b8d98f2d91026658f27a549edb38b79e01640515d726d883` |

  After the closeout, name its merge commit first: `revert -m 1 --no-edit $CLOSEOUT_MERGE $WEB_MERGE`. If anything else has
  reached `main` since, the comparison says STOP: then the later change has to be looked at first.
- **CPI.** Only if the program itself is wrong; the website does not depend on it. In a new clone, because a revert
  overwrites the `config.toml` of the clone it is made in. The file is kept out of the result: with it in, the next pull
  would overwrite a saved key.
  ```bash
  git clone -q https://github.com/elmatthe/CPI-Webscraper cpi-back && git -C cpi-back switch -q -c rollback/cpi &&
  git -C cpi-back revert -m 1 --no-commit $CPI_MERGE && git -C cpi-back rm -q --cached config.toml &&
  git -C cpi-back commit -q -m "Back to 0.3.0; config.toml stays untracked" &&
  same "$(git -C cpi-back diff --name-only $CPI_WAS HEAD)" config.toml "0.3.0, only config.toml is not tracked" &&
  git -C cpi-back push -q origin rollback/cpi &&
  gh pr create -R elmatthe/CPI-Webscraper --base main --head rollback/cpi --title "Back to 0.3.0" --body "Reverts $CPI_MERGE"
  ```
- **Only Yahoo Finance is wrong.** No way back is needed. `gateway: ""` in `_data/market_data.yml` switches it off on both
  pages, and they say so. For the desktop programs too, the owner switches the source off at the gateway (its README,
  "Roll back").
- **Gateways.** Nothing is deployed, so there is nothing to undo. `wrangler rollback` could not return the market-data
  gateway to a version before 1.3.0.
- **Users.** Remembered keys and the source order in their browsers survive both directions. (Holdings and results are never
  stored; a user keeps them by exporting.) Programs already downloaded keep working, old and new.
- **Publishing again later.** Merging the same branch again does nothing after a rollback. Revert the revert, add the
  correction, and start at step 1 with the new commits of both `main`s.
