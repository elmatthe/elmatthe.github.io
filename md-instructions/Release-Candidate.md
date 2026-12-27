# Release candidate: what would be published, what was checked, and how to publish it

State on 2026-12-26 (P04-B-VERIFY). **Nothing here is published, and it must not be published yet: Microsoft Defender removes
three of the four downloads** (section 3). No merge, release or deployment has been made. Publishing needs four things first:
planning's acceptance of this candidate, downloads that Defender lets pass and an explanation of its verdict, the owner's
confirmation of the security step that the private tracker names, and an explicit go-ahead. UI/UX work has not started.

| | Planning's verdict |
|---|---|
| P00 | Accepted |
| P01, P01-R1, P02, P02-R1, P03, P03-R1, P04-A | Accepted, qualified pass |
| P04-B: security update, candidate, preparation of the owner's acceptance | Its revisions (website `838fbda`, CPI `f75ed41`) are accepted, as the owner has passed on |
| P04-B-VERIFY: the acceptance tests, which the owner has handed to the agent; notes on Smart App Control on the pages; criteria for later | Executing. This document is its result and waits for planning's review |
| P04-C: publication and closeout | Pending |
| Progress | 85% of the weighted plan |
| Audit findings | 83 of 91 (HIGH 3 of 3, MEDIUM 19 of 22, LOW 61 of 66). The other eight are deferred on purpose: section 6. No other finding is open |

Each result below says who stands behind it:

- **P**: planning checked it itself, in its reviews of P03-R1 and P04-A.
- **A**: reported by the agent (Claude Code on HOME-PC, Windows 11), 2026-12-26. Planning has read the reports up to P04-B;
  it has not repeated the runs on Windows, in Excel or in the browser.
- **Not done**: nobody has.

## 1. The candidate

| Part | Branch | Revision |
|---|---|---|
| CPI program | `elmatthe/CPI-Webscraper`, `fix/pre-ui-cpi-data-integrity` | `f75ed41ef23aa075ec5d79ba00001ff5fdfabe53` |
| Website and the other three programs | `elmatthe/elmatthe.github.io`, `fix/pre-ui-functional-remediation` | the head that planning accepts; the P04-B-VERIFY report names it (a file cannot hold its own commit) |
| In production today | `main` of both | CPI `ce77f5d2187cac793c9e407e56c6309a34548b08`, website `41cc0eb33b29a399a90f806739831d483764d508` |

Changed since the accepted P04-B (website `838fbda`; CPI is the same revision):

- the pages: the four setup guides say that Windows 11 with Smart App Control turned on blocks the launcher, and point to the
  web app; their Troubleshooting leads there too. The four tool pages have one line about it beside the download. One line of
  style keeps the note's headline in sight, and a test presses every link to it;
- the CPI guide no longer says that the web app's US data waits for a gateway to be set up: it has been running since 2026-11-24;
- the check on GitHub's Macs, still started by hand: one more step, with a copy that Safari has downloaded;
- two tests of the market-data gateway wait longer before their caller leaves; the gateway itself is the same;
- these documents, and the criteria for later (`Open-Acceptance-Criteria.md`).

**No download, figure, script, date, program, provider, gateway or site setting has changed.** P04-B had changed the Stock
program (one pinned package), CPI's check before a release (`scripts/verify.py`) and tests.

**Why the Stock program was rebuilt.** It pinned Pillow 12.2.0, the library that writes and converts its charts. 57 published
security notices cover that version, two of them critical; 13.0.0 is the newest release and closes all but one. The
program opens only charts that it has just drawn, so the danger was small, but planning decided not to hand out a version
that is known to be vulnerable when a corrected one exists. The one that is left (LOW, GHSA-rr9w-vmjp-9cg9) is in
`ImageMath`, which none of the programs uses, and its correction is not released yet. No other package was changed. (A)

**Downloads.** All four are byte for byte the files of P04-B; three of them are those accepted before it, too (P).

| File | Bytes | SHA-256 | Git blob |
|---|---|---|---|
| `cpi-web-scraper.zip` | 230,633 | `29d11c5c9be7d120bc8ead629242e95d36f98f129a51cec888d6cc1a8401211a` | `bee5458918f22cd5c7a809aabe279ebda5130b7a` |
| `monte-carlo-retirement-simulator.zip` | 48,146 | `b4fdbc9ea07f0844b32b7e382e7a263abfb2eb68151aac80eaf509956b10cbd9` | `6f14328c8b590b2da87c42e9a074ef78920905ea` |
| `portfolio-rebalancer.zip` | 131,748 | `2009baf3402eb70be18b32584f47486ce0dc51fae2a06c4693e2471b3f632bf3` | `a1e037af552bc5a18c2fe8a662b12a0f79fce4c4` |
| `stock-data-dashboard-tool.zip` | 135,999 | `d1be8bd8569bbe03e6fdd2a7ec776c36c916e2a66e994d4b6822e1c67905544b` | `55918a3861fd4aa8487f3bc3e703216780fcbf43` |

To get exactly these files before publication, put the file name at the end of this address. It names a fixed commit, so
its content cannot change:
`https://github.com/elmatthe/elmatthe.github.io/raw/f4a940c8ea98478a83eb4d2e54e6711bd63dd804/projects/`

## 2. What was checked

| Area | Result | By |
|---|---|---|
| Automated tests on this machine | JavaScript 527, shared Python 653, Stock 318, Rebalancer 57, Monte Carlo 70, CPI 308 passed; none failed (P04-B; the first two again now, and CI repeats all). CPI skips 7 tests that need real Excel; they are in section 3 | A |
| The pages in a browser, all outside services simulated | 11 suites, 989 checks, none failed, on the strict Jekyll build with the new notes. 48 of them are new, and each failed before the change that it is for | A |
| Is our own build of the site what GitHub publishes? Tried with today's published commit | yes, all 85 files: 57 byte for byte, the scripts and ZIPs among them; 28 differ only by the site's address and compressed CSS, which GitHub adds | A |
| GitHub CI on the accepted P04-B commit | [7 of 7 jobs](https://github.com/elmatthe/elmatthe.github.io/actions/runs/51997772076) | A |
| GitHub CI on this commit | in the P04-B-VERIFY report. [One run](https://github.com/elmatthe/elmatthe.github.io/actions/runs/52050637464) on an earlier commit of this checkpoint failed in one of the 53 gateway tests, by chance: the test took a request to be out after 400 ms. The cause was reproduced, and the test waits longer now | A |
| **The four downloads in Edge and Chrome, on Windows 11 with Microsoft Defender** | **three of four are removed** in both browsers; today's published four arrive whole in both (section 3) | A |
| Stock with Pillow 13.0.0 against 12.2.0, four cases with up to 1,043 days and 5 tickers | 61 of 61: every figure the same to the last bit, every chart and every exported PNG and JPG the same to the pixel, workbook and CSV files the same | A |
| Stock, an installed copy with the old Pillow | the next start notices the changed pin, exchanges only that package and opens after 9 s; the one after needs 3 s. A package changed by hand is noticed and put right. Without the Internet the old environment comes back and works | A |
| Pillow 13.0.0 is available ready-made | for Python 3.11 to 3.14 on Windows and on Macs, Apple and Intel, from macOS 12 on: 16 of 16 | A |
| The four ZIPs built again from two new clones | byte for byte the same, whatever line ends the clone has | A |
| The reproductions accepted in P01 to P03-R1, on the packaged programs | 15 of 15 as accepted (P04-A). In one of them only the wording of a message differs, as changed in P03 | A |
| Monte Carlo and official-rate tests, run by planning itself | 35 of 35. In page and packaged program: both P03-R1 cases, 100 plans that end at exactly $0, one cent left at the largest amount: all right | P |
| Official rates saved by today's published version are not used after the update | right day on first load, new copies reused | P, A |
| Update and return in one browser: published, candidate, published, candidate | 25 of 25: remembered keys and the source order stay, the sample holdings give the same plan in both versions, old rates are never used | A |
| CPI configuration at `93a6aaa`, run by planning itself | the example equals the default; blank ones are accepted; `config.toml` is ignored, made at the first start, and kept when it exists; a key that is only staged is found, and the check passes once it is gone | P |
| CPI `scripts/verify.py`, in a new clone and in the copy here | every gate passes; 13 faults, put in one at a time, are each reported. Among them: a key that is only staged, and a key in a clone that holds none to compare with (the check of P04-A let that one pass) | A |
| CPI start with every kind of configuration file | 21 of 21: missing, blank, existing, five damaged kinds, an older key taken over; the key is never printed and no file is overwritten | A |
| Copies in step | 29 of the 30 CPI files are those of its repository, the other is the public workbook; the 18 shared market-data files equal both desktop copies | P for P04-A, A for this state |
| Keys in what would be handed out | none in the tracked files of either candidate, in what is staged, in the four ZIPs or in the configuration examples. This says nothing about older revisions | A |
| Contents of the ZIPs | only tracked files; no private workbook, report or environment; the sizes on the pages are right | A |
| The commands of sections 7 and 8, taken from this file and run against throwaway repositories, with stand-ins for GitHub and the published site | all 33 cases end as they should: publication, closeout, a new window, repeated blocks, and the way back before and after the closeout; and 25 mistakes and changes from outside, each of which stops it. Step 6 ran for real. On GitHub's own data of the last pull request the checks give the right answers too | A |
| Independent review of those commands, of the CPI configuration and of the security changes (Codex, public files only) | "Yes, after corrections." Its eight points were tried and corrected, and its examples are now cases of the rehearsal. The corrected text has not been reviewed again: one review was planned. The commands are the same since | A |
| Independent review of the notes on Smart App Control and of the new step on the Macs (a second agent without this one's reasons; not planning) | nine points, all about this checkpoint's own work, all corrected. The two that mattered most: links to the note ended with its headline under the bar at the top of the page, and the step on the Macs passed even when Safari had downloaded nothing. It found every sentence of the notes in agreement with Microsoft's pages | A |

The figures covered by these tests: budgets in whole and fractional shares, overselling, funding warnings, typed and
official rates, source order and fallback, consent to older prices, coverage of price history, currencies and units,
finished sessions, weeks and months, horizons and YTD, annualized figures, correlation, beta and rolling volatility,
seeded simulations, ruin, undefined figures, and the 19 CPI columns with what a merge must keep. This is not a claim that
every figure is right in every case; section 6 lists what is known to be open.

## 3. On real machines

**Windows 11, from the four ZIPs above, extracted by Windows itself (A)**

| | Monte Carlo | Rebalancer | Stock | CPI |
|---|---|---|---|---|
| First start, until the window is there | 24 s | 10 s | 38 s | 19 s |
| Second start | 3 s | 2 s | 4 s | 2 s |
| Closing | exit code 0, nothing left running | same | same | same |
| Program ends with an error | the launcher says so and returns the code; the next start works | same | same | same |

- With the real mouse and keyboard: 27 of 27 workflows, among them wrong input, exports, and settings, source order and
  remembered keys after a restart. A key that was removed is gone. Step B5 was repeated with the new Stock program.
- The packaged Monte Carlo is the corrected one: with 1,000,000,000,000 withdrawn, $500 or $1 left is success and $0
  is not, in the window, the workbook and the CSV file.
- **Real Excel (16.0), throwaway copies only.** The preservation test passes on a copy of the original workbook and on
  the public one, 10 of 10 each; both originals are unchanged. Exports of the other three programs open and hold the same
  figures, 41 of 41; the workbooks of the new Stock program open without repair, with all eight charts in place. A
  macro-enabled file (`.xlsm`) and the 1904 date system: 19 of 19.
  One first attempt was refused with "Excel did not accept the request" and changed nothing; the next one worked.
- **Part E of section 5 in one go:** the packaged CPI program, real mouse, keyboard and Excel, a copy of the original workbook;
  Statistics Canada and FRED simulated with the published figures of the four months. Those months are right and the 1 typed
  in before is gone. The other 1,364 months, all formulas, formats and charts are as before, the model calculates as before,
  and the original is unchanged.
- **Display scaling**, simulated inside the programs; the PC's own setting was not touched. At 100% everything fits. At
  125% and 150% some controls are outside the window or a dialog (section 6). The published versions are the same.
- **Network folder:** only this PC's own share, in P03. No other computer's share was available.

**Downloaded as a visitor does it, on the same PC (A).** Edge 159, Chrome 159 and Firefox 149, each with a new profile, with
Microsoft Defender and Smart App Control on. Nothing was allowed, restored or switched off.

| | This candidate, from the address in section 1 | Published today, from the site |
|---|---|---|
| Edge and Chrome | Only the Rebalancer arrives. **Defender removes the other three as `Trojan:Script/Wacatac.B!ml`, "severe".** The same in a second try | all four arrive whole |
| Firefox | all four arrive whole. Asked to look at them, Defender names the same three | not tried |
| The Rebalancer's starter, extracted by Windows and opened as a double-click does it | **Smart App Control** refuses it: "An Application Control policy has blocked this file. Dangerous file extension from the web." Nothing starts | not tried; by the same rule the same |

*Defender's verdict.* What is known about it:

- It is about the ZIPs as a whole. Unpacked, everything inside all four is clean for Defender. So is the Stock ZIP of P04-A,
  which differs from this one in the version number of one package.
- The ZIPs hold what this repository holds, byte for byte: readable text, and in the CPI one a workbook without macros. There
  is no program file in them.
- It came from Microsoft's cloud in the same second as the first download. Files that it has not seen before are
  [judged there](https://learn.microsoft.com/en-us/defender-endpoint/configure-block-at-first-sight-microsoft-defender-antivirus).
  No file of this candidate had gone through a browser before, so no earlier test could show it. Since then Defender on this
  PC names the three files wherever they lie, downloaded or not.

This points to a false alarm. But only Microsoft can take it back, and until then visitors with Edge or Chrome and Defender would
get an error in place of three programs that they can download today (section 6). The files were not changed to make the
verdict go away: that would show nothing about them.

*Smart App Control.* Microsoft [lists](https://support.microsoft.com/topic/60343058-66f2-4548-b978-e484e13abe89) `.bat` among the types
that it blocks when they come from the Internet, and [says](https://support.microsoft.com/en-us/windows/security/threat-malware-protection/smart-app-control-frequently-asked-questions)
that no single file can be let through. The same file without the mark of a download starts; the times in the table above are
from such files. The pages say now that Windows blocks the starter, and point to the web app.

**macOS, on GitHub's Macs, from the same ZIPs (A).** Apple silicon, borrowed for some minutes. The check is only started by hand
(`.github/workflows/macos-check.yml`). The table is from [this run](https://github.com/elmatthe/elmatthe.github.io/actions/runs/51995730327) in P04-B.

| | macOS 26.7 | macOS 15.8 |
|---|---|---|
| Python and Tk | 3.14 from python.org, Tk 9.0 | 3.11 from python.org, Tk 8.6 |
| Setup of each program with its real packages; then a lost file, another version, a broken environment and a changed list, each put right | right | right |
| First start from the ZIP until the window is there: Monte Carlo, Rebalancer, Stock | 33 to 41, 6 to 8 and 26 to 35 s | 19 to 31, 5 to 6 and 16 to 22 s |
| Second start | 2 to 5 s | 2 to 4 s |
| Figures and exported files of B3, B4 and B5 | as on Windows | as on Windows |
| Closing, Command-Q, a program that ends with an error, the `.command` file alone, opened through Terminal | as C5 and C6 say | same |
| The programs' own tests in the environment that setup made | 70, 57 and 310 passed | 70, 57 and 310 passed |
| No Python that fits: the menu comes, *Cancel* stops and says what to do, *Homebrew* installs Python 3.13, and all three programs work with it | right | not tried |

The programs were worked from inside: fields filled, buttons pressed and files read back by a script. **So this does not show that a
person can see and reach everything.** Nobody looks at that screen, and it is small (1024 x 768): in the pictures taken there two
windows do not fit (section 6).

**Downloaded copies, on the same kinds of Mac** ([this run](https://github.com/elmatthe/elmatthe.github.io/actions/runs/52053089715)). Safari
fetched the three ZIPs from a web server on the Mac itself and unpacked them. Every file is the candidate's, byte for byte, and
carries the mark of a download. Opened as a double-click does it, each launcher is stopped by a message of its own:
"'Setup_and_Run-….command' Not Opened. Apple could not verify '…' is free of malware that may harm your Mac or compromise your
privacy", with *Done* and *Move to Trash*. After *Done* nothing has started, and *Privacy & Security* offers *Open Anyway*. That is
what C2 expects.

Not shown: going on from there, which takes a person and a password; an Intel Mac; the site's own address in Safari. HOME-MACOS
could not be reached from this PC.

## 4. Live sources

"Live" means: a real service on the Internet is asked. No live source, key or production gateway was used by the agent in
P04-A, P04-B or P04-B-VERIFY, and none will be without an explicit yes from the owner. A key is typed into the program or the
page by the owner, never into a chat.

**What is asked without pressing anything**, measured with every connection refused (A):

| When | Asked |
|---|---|
| The Monte Carlo or the CPI program or page is opened | nothing |
| The Stock program is opened, or its page on the real site | the site's gateway, once: is Yahoo Finance available? |
| The Rebalancer program is opened, or its page on the real site | the same, and the Bank of Canada, once, for today's rates (the European Central Bank if the Bank does not answer) |
| The Rebalancer page of the candidate, on the owner's PC | the Bank of Canada only |
| A program is set up for the first time | the Python package index, for the packages |

None of these requests contains a holding, an amount or a key.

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

## 5. Acceptance tests

The steps were written for the owner, who has handed all of them to the agent (2026-12-26). They stay here so that anyone can
repeat one. **"Simulated"** means that a stand-in answered for the real service named in the step: the program or page did what
the step says, and nothing is known about the service. No step was done by a person.

| Step | Result | What was done |
|---|---|---|
| A1, A4, A8 | Passed, services simulated | in a browser, on the pages of this revision |
| A2, A3, A5, A6, A7 | Passed | the same; the workbooks of A4 and A6 were also opened in real Excel |
| B1 | **Not passed** | in Edge and Chrome, Defender removes three of the four (section 3). What arrives has the right SHA-256 |
| B2 | Passed with copies that were not downloaded | the downloaded starter is refused, as part B expects. Without the mark each program opens after 10 to 38 s |
| B3, B5 | Passed | packaged programs, real mouse and keyboard |
| B4 | Passed, services simulated | the same |
| B6 | Passed | |
| B7 | Passed, scaling simulated | this PC's display is set to 100%; 125% and 150% were simulated inside the programs |
| C1 | Passed, the site simulated | GitHub's Macs, by a script: Safari, from a web server on the same Mac |
| C2 | **In part** | the same: macOS stops each launcher with the message that part C expects, and offers *Open Anyway* afterwards. Nobody chose it: that takes a password |
| C3 | Passed | GitHub's Macs, by a script, from copies without the mark of a download |
| C4 | **In part**, services simulated | the same: figures and files are those of Windows. Nobody looked at the windows, and on that small screen two do not fit |
| C5, C6 | Passed | the same |
| C7 | Passed | the same: broken setups and a program that ends with an error say what to do and name the log |
| D1 | Passed, services simulated; **not done live** | with the real mouse and keyboard |
| D2 | Not done | optional, live, needs keys |
| E1 to E4 | Passed, services simulated; not with a real FRED key | packaged program, real Excel, a copy of the original workbook |
| E5 | Passed, services simulated | with a made-up key |
| E6 | Nothing to test yet | the way is tried with throwaway clones; it is for the day when the owner updates their own copy |
| F1 to F4 | Only after publication | |

"(live: …)" names the real service that a step asks; section 4 says what for. A to E come before the publication, F only after it.

**Never switch off a protection for this list:** not Smart App Control, not Microsoft Defender or SmartScreen, not Gatekeeper.
A matching SHA-256 proves that you have the tested file. It does not prove that a warning is wrong. Every warning or block is
a result: write it down word for word.

### A. Website candidate (15 minutes, on HOME-PC, before publication)

The candidate pages run on one PC only, from a starter that the agent's report names; its start page has the links.
Beside it are two files with made-up prices: `prices-for-check.csv` (one row for each weekday until
yesterday, in CAD: UPTEN costs 100, and 110 in the last 180 days; DOWNQUARTER costs 200, and 150 in the last 90) and
`broken-prices.csv` (the price `"12,50"` on line 3).

- **A1.** The Projects page and the four tools open (live: Bank of Canada, by the Rebalancer). The downloads say 47, 225,
      129 and 133 KB.
- **A2.** *Monte Carlo:* leave every value, type seed `2026`, run. You get **94.9%**, $1,801,430 at retirement, a final
      median of $5,000,296 and 51 failed of 1,000. *Download CSV* has the same figures.
- **A3.** *Monte Carlo:* volatility `-5` is refused with the reason, and the field is marked.
- **A4.** *Rebalancer:* two holdings, `VEQT.TO` and `XIU.TO`, 10 shares and 50% each, your own prices 100 and 300, mode
      Rebalance. The plan buys 10 VEQT.TO and sells 3.3333 XIU.TO, C$1,000 each. The Excel and CSV downloads agree.
      (live: Bank of Canada, when the page opens)
- **A5.** *Rebalancer:* move Yahoo Finance down one place and reload the page. The order stays. Move it back.
- **A6.** *Stock:* "Your CSV files" with `prices-for-check.csv`, 1Y. UPTEN is +10.00%; DOWNQUARTER is -25.00% with a
      drawdown of -25.00%. The workbook downloads and opens.
- **A7.** *Stock:* `broken-prices.csv` is refused, and the message names line 3.
- **A8.** *CPI:* date range 2023-11 to 2024-02 without a key (live: Statistics Canada). Column B is 158.8, 158.3, 158.3,
      158.8; the US columns stay empty.

### B. Windows programs (30 minutes, before publication)

| When you double-click a downloaded program, Windows says | What that is | What you do |
|---|---|---|
| *Windows protected your PC*, with *More info* | A question of reputation: the file is from the Internet and not signed. Expected | If B1 was right and you want to go on: *More info*, *Run anyway* |
| *Smart App Control* or an *Application Control policy* has blocked the file | A rule for the type of file: every `.bat` from the Internet is refused, whatever is in it (section 3). Expected when Smart App Control is on | Leave it on. Note "download blocked by Windows". Go on with the copy that the agent has put on this PC: B1 shows that it is the same file, and it was not downloaded |
| A threat with a name, *Threats found*, or the file is gone | A detection | Stop. Allow nothing and restore nothing. Write the name down and tell planning: nothing is published before it is explained |

- **B1.** Download the four ZIPs in your browser from the address in section 1. In PowerShell, `Get-FileHash <file>`
      gives the SHA-256 of the table for each (in capital letters). The same for the agent's copies, if you use them.
- **B2.** Extract each ZIP into a new folder and double-click `Setup_and_Run-…bat`. Note what Windows says and follow the
      table. The window opens within about a minute. (live: the Python package index; the Rebalancer asks the site's gateway
      and the Bank of Canada at each start, the Stock program the gateway)
- **B3.** *Monte Carlo:* portfolio 150000, contribution 10000, 30 years to retirement, spending 60000, pension 18000,
      seed 2026, the rest as it is, and a new `.xlsx` name. The window says 94.9% (51 of 1,000 failed) and $1,801,430
      at retirement. The workbook opens and has the final median too: 5,000,296.
- **B4.** *Rebalancer:* the holdings of A4. As you type, each gets a price (live: Yahoo Finance). Put your own prices,
      100 and 300, in their place with *My price*: the plan has the trades of A4. *Export Excel*. Under *Sources*, move Yahoo
      Finance down one place, close the program and start it again: the order is kept. Move it back.
- **B5.** *Stock:* data source Offline CSV, offline folder `test-files`, 2024-01-02 to 2024-01-04, Daily. Total Return is
      0.010000 for AAPL, 0.040000 for MSFT and 0.008333 for XIU.TO. (Annualized figures of two days mean nothing.)
      *Export Results*. In Excel, widen the Date column: it shows ######## at first. Eight charts are in the workbook.
- **B6.** Each program starts again within a few seconds. Closing it closes its black window too; the one of CPI waits
      for a key.
- **B7.** If your display is set to 125% or 150%: maximise the Stock, Rebalancer and Monte Carlo windows, then every
      button of these windows is there. The *API keys* dialog of the Rebalancer stays taller than the screen (section 6).

### C. macOS programs (30 minutes, on the Mac, before publication; not for CPI)

What macOS says about a downloaded program that Apple does not know: *Not Opened*, because Apple could not verify that it is
free of malware (older versions: *cannot be opened*). That is expected, and C2 says how to go on. If it says that the program
*will damage your computer*, *is damaged* or *contains malware*, or puts it in the Bin: stop, override nothing, write it down
and tell planning.

- **C1.** Download the three ZIPs in the browser. Safari unpacks them by itself unless *Settings > General > Open "safe"
      files after downloading* is off; the check needs the ZIP. `shasum -a 256 <file>` in Terminal gives the SHA-256 of
      the table.
- **C2.** Unpack in Finder and double-click `Setup_and_Run-…command`. If macOS stops it: *Done*, not *Move to Trash*. Within an
      hour, *System Settings > Privacy & Security*, far down, *Open Anyway*, and your password; once for each program.
      (live: the Python package index; at each start the Rebalancer asks the site's gateway and the Bank of Canada, the Stock
      program the gateway)
- **C3.** Without Python 3.11 to 3.14 it offers Homebrew or python.org and waits for your choice. Then it sets itself up
      and the window opens. Note your macOS version and the Python version that it names.
- **C4.** B3, B4 and B5 give the same results here (B4 live: Yahoo Finance), and the exported files open. If something is
      not in sight, make the window larger (Stock needs about 1340 x 780 points), and note what it was and how large your
      screen is.
- **C5.** Quit and start again: within a few seconds, without setting up again, with the source order kept.
      (The Terminal window may stay open. That is a setting of Terminal.) After closing, `pgrep -fl scripts/main.py` in
      Terminal prints nothing.
- **C6.** Copy one `.command` file alone to the Desktop and double-click it. It says that `scripts/bootstrap.py` is missing
      and to extract the whole ZIP again. (macOS may stop the copy first, as in C2.) Delete the copy.
- **C7.** If anything fails, keep the whole text of the Terminal window. The last lines say what to do and name a log.

### D. Live prices and rates (10 minutes, before publication)

- **D1.** In the desktop Rebalancer, remove the holdings and type `AAPL`: its price says "Yahoo Finance", in USD.
      *Exchange rates* shows USD in CAD with "Bank of Canada" and its last business day, as on the Bank's website.
      (live: Yahoo Finance, Bank of Canada)
- **D2.** Optional: the European Central Bank row of section 4, and one ticker for each key of your own. (live: the ones you
      choose)

### E. CPI and your workbook (10 minutes, before publication; your own FRED key)

- **E1.** Copy your workbook to a new folder. **Only ever choose the copy.** In the copy, type 1 over the value of
      2024-01 in column B of the sheet `CPI_Downloader`, save it and close it.
- **E2.** Start the CPI program from the ZIP. Choose the copy and the date range 2023-11 to 2024-02, type your key,
      *Download & Write to Excel* (live: FRED, Statistics Canada). If it says that Excel did not accept the request, nothing
      was changed: try again.
- **E3.** The rows of those months show 158.8, 158.3, 158.3, 158.8 in column B and 307.051, 306.746, 308.417, 310.326 in
      column G: the 1 is gone. The seasonally adjusted columns may differ a little from before: the agencies revise them.
- **E4.** Every other month, your own notes, formulas, formats and charts are as before. Ctrl+Alt+F9 recalculates the
      model.
- **E5.** After a download with *Remember* ticked, the key is there at the next start. After a download without the tick, it
      is gone at the next start (live: FRED, Statistics Canada).
- **E6.** Before you update your own copy of the CPI repository: copy its `config.toml` to another folder first, and follow
      Decisions #014 there.

### F. Only after publication (15 minutes)

- **F1.** Ten minutes after the site was built, download the four ZIPs from the project pages in Edge or Chrome, on a PC with
      Microsoft Defender. The SHA-256 values are those of section 1.
- **F2.** A2 and A6 give the same results on `https://elmatthe.github.io` (live: the site's gateway, when the Stock page opens).
- **F3.** Section 4, "After publication" (live: Yahoo Finance, Bank of Canada, Statistics Canada, and FRED with your own key).
- **F4.** A browser that used the site before still has its source order and remembered keys (live: the site's gateway and the
      Bank of Canada, when the Rebalancer page opens).

## 6. What stays open

**The first point stops the release.** None of the others does, in the agent's judgement. Planning and the owner decide.

**Microsoft Defender removes three of the four downloads** (section 3). Publishing now would put three files that visitors
cannot download in the place of three that they can. Microsoft's [way](https://learn.microsoft.com/en-us/defender-xdr/developer-faq)
for a wrong verdict: submit the files as their developer, which needs a Microsoft account, and wait for the final answer. Then
the four are downloaded again in Edge and Chrome. If Microsoft takes the verdict back, this candidate stays as it is. If not, planning
decides: any other file is a new candidate.

**Deferred findings, unchanged.** Their criteria are in `Open-Acceptance-Criteria.md`.

| Where | Findings |
|---|---|
| UI/UX redesign | WEB-02, WRB-02, WRB-04 (MEDIUM); WRB-07, WRB-08 (LOW); and the "Price files" field of the Stock page on small phones, which is not one of the 91 |
| Gateway maintenance | GW-01, GW-02, GWC-02 (LOW) |

**Seen during this work and left as it is.** The first six are the same in the published version.

| What | Kind |
|---|---|
| **With Smart App Control on, Windows 11 refuses the starters of all four programs** (section 3). The pages say so now and point to the web app. The READMEs inside the ZIPs still speak only of SmartScreen: changing them would change the ZIPs | The READMEs: with the next version of the programs. To make them start on such a PC, another kind of starter would be needed, with a signature; a `.bat` cannot carry one. For planning to decide later |
| At 125% and 150% scaling some controls of the desktop programs are outside their window or dialog: *Fetch & Analyze* and *Export* of Stock and some buttons of the others until the window is maximised; in the Rebalancer's API-keys dialog *Forget all keys* at 125% and the Alpaca fields at 150%, on a 1080-line screen (LOW) | Accepted by planning as a criterion for the desktop programs (`Open-Acceptance-Criteria.md`). Not part of the website's redesign |
| On a small screen two desktop windows do not fit, as seen on GitHub's Mac (1024 x 768). The Stock window ends before *Export folder*, *Fetch & Analyze*, *Export Results* and *Clear*; on a Mac it needs about 1340 x 780 points for everything. The Rebalancer stacks its two halves on a screen narrower than 1100 points, and its list of holdings then shows one of them at most. From 1280 x 800 on it shows two or more, and it scrolls (measured on Windows with simulated screens) (LOW) | A criterion for the desktop programs now, beside the one above |
| The Date column of Stock's workbook shows ######## until it is widened. The dates are right | later UI improvement |
| Half cents are shown rounded up on the page and to the even cent on the desktop. The amounts are the same | documented limitation |
| A folder named exactly like a variable, such as `%TEMP%`, cannot be started by Windows' command processor | documented limitation |
| Once in six tries, an update that failed for want of the Internet ended with "The existing .venv is in use" as its last line; the real reason stood above it. The old environment came back and worked | documented limitation |
| One notice is left for Pillow 13.0.0 (LOW, `ImageMath`; Stock and Monte Carlo, neither uses it) | later maintenance, when the corrected version is released |

**Limits of what is known.**

| Subject | Limit |
|---|---|
| Platforms | macOS: only on GitHub's Macs, by a script (section 3). A person at a Mac, *Open Anyway* with a password, and an Intel Mac: not tried. Windows 11 only, one PC, one display setting. A share on another computer: not tried |
| Acceptance | Done by the agent, mostly by script. It can miss what a person would notice at once |
| Live sources | The programs have not been tried with any since 2026-11-24. Free sources can change, slow down or stop; the programs then say so |
| Spreadsheets | Exports were opened in desktop Excel only. In CSV files, text cannot start a formula when they are split at commas, semicolons, tabs or line breaks; another separator chosen by hand is not covered |
| CPI workbooks | `.xlsx`, `.xlsm` and the 1904 date system work in real Excel. A file with VBA code was not tried: Excel saves it itself, with macros off |
| Exchange closures | The scheduled holidays of New York and Toronto are known. An unscheduled closure or another exchange's holiday marks a figure as unconfirmed; it does not change it |
| Large and small numbers | The Rebalancer refuses amounts of 10 trillion or more. Monte Carlo holds every cent up to about 70 trillion. Page and desktop can differ in the last digit of a random draw |
| First visit after the update | Exchange rates saved by the old version are not used, so the Rebalancer page asks a central bank once. If none answers, there are no rates until one does or you type one |
| First ten minutes after publication | A browser that holds old files of the site may mix them with new ones, and a page may not start. Reloading later cures it |
| Version numbers | The programs keep those of the published ones (1.2.0, 0.4.0, 1.4.0, 0.6.0). Size and SHA-256 tell them apart |
| Date on the pages | They still say "Updated Nov 3" or "Nov 4, 2026". The closeout sets the day of publication (approved by planning) |

## 7. How to publish, in this order

Not before steps 1 to 4. **Merging into the website's `main` is publishing:** GitHub builds the site from it by itself, and
there is no step between. So everything is checked before that merge. GitHub enforces none of it: neither `main` is
protected, and this plan changes no setting. No tag, GitHub release, gateway deployment, forced push or rewritten history is
part of it.

**The exclusive window.** From step 5 until step 14 has passed, both repositories belong to this procedure alone: no other
person, agent session or scheduled agent, no second computer, and no edit on github.com. The same holds for step 16 and for
section 8. Close or pause everything else that could push first. Each merge is preceded, in the same command, by a check
that neither branch has moved, that the pull request is the accepted commit, and that the merge GitHub has prepared has
exactly the accepted files.

**If a line says `STOP`, or anything interrupts:** merge nothing more and find out why. If both revisions are still the accepted
ones, go on with the block that stopped. If one of them has changed, steps 1 to 4 no longer cover it: start there again.
(Between the two merges the site is unchanged, and it can stay so for as long as needed.)

The commands are for Git Bash with `gh` signed in, in one window. A block ends at the first thing that is not as expected; an
empty answer is never `OK`. A block can be repeated: one that opens a pull request finds the open one, and one that merges says
`STOP` once it has merged. If `gh pr merge` ends with an error, the next block says whether it merged all the same. In a new
window, go to the folder `publish`, run the first block of step 5 again and then `. ./notes.sh`, which holds every name so far.

1. **Planning accepts** both revisions of section 1.
2. **Acceptance.** Defender's verdict (section 6) is explained, and all four downloads arrive in Edge and in Chrome on a PC with
   Defender. The other tests are done (section 5); the owner says in writing that the points not tested there are accepted, or
   which of them come first.
3. **The owner confirms** the security step that the private tracker names.
4. **The go-ahead to publish,** in writing, for these two revisions. It says whether section 8 is included; otherwise going back
   needs a go-ahead of its own.
5. **Freeze.** From here no commit goes to either branch. First the names and the checks. `NEW` and `OLD` are the SHA-256 of the
   four ZIPs in sections 1 and 8.
   ```bash
   CPI_REPO=elmatthe/CPI-Webscraper; CPI_BRANCH=fix/pre-ui-cpi-data-integrity
   CPI=f75ed41ef23aa075ec5d79ba00001ff5fdfabe53; CPI_WAS=ce77f5d2187cac793c9e407e56c6309a34548b08
   WEB_REPO=elmatthe/elmatthe.github.io; WEB_BRANCH=fix/pre-ui-functional-remediation
   WEB=PASTE-THE-ACCEPTED-WEBSITE-COMMIT; WEB_WAS=41cc0eb33b29a399a90f806739831d483764d508
   NEW="29d11c5c9be7d120bc8ead629242e95d36f98f129a51cec888d6cc1a8401211a b4fdbc9ea07f0844b32b7e382e7a263abfb2eb68151aac80eaf509956b10cbd9 2009baf3402eb70be18b32584f47486ce0dc51fae2a06c4693e2471b3f632bf3 d1be8bd8569bbe03e6fdd2a7ec776c36c916e2a66e994d4b6822e1c67905544b"
   OLD="74e4a5de668c949fe165c321f7e146cf72c9ef0add2ad3e07bad36cf04b977bd 5b190286a0c9f6aa39fb0f0f71527326e3c789f6ae60920e21bc1e9a1a14397c cb2b64193826c6f0cb21f273a3b7dce5c027a8c9d307cc810bd5f335557c8b67 030f08e15d3480a7b8d98f2d91026658f27a549edb38b79e01640515d726d883"
   note() { printf '%s=%q\n' "$1" "${!1}" | tee -a notes.sh; }
   same() { if [ -n "$1" ] && [ "$1" = "$2" ]; then echo "OK    $3"; else echo "STOP  $3: is '$1', should be '$2'"; return 1; fi; }
   none() { if [ -z "$1" ]; then echo "OK    $2"; else echo "STOP  $2, but there is: $1"; return 1; fi; }
   sha() { git -C "$1" rev-parse -q --verify "$2"; }
   tree() { sha "$1" "$2^{tree}"; }
   parents() { git -C "$1" rev-list --parents -n 1 "$2" | cut -d' ' -f2-; }
   # frozen <clone> <its main before> <branch> <accepted commit>
   frozen() { git -C "$1" fetch -q --prune origin &&
     same "$(sha "$1" origin/main)" "$2" "$1: main has not moved" &&
     same "$(sha "$1" "origin/$3")" "$4" "$1: the branch is the accepted commit" &&
     same "$(git -C "$1" merge-base "$2" "$4")" "$2" "$1: the accepted commit contains all of main"; }
   # open_pr <repository> <branch> <title> <text>: opens the pull request, or finds the open one
   open_pr() { URL=$(gh pr list -R "$1" --head "$2" --base main --json url --jq '.[0].url // ""') || return 1
     [ -n "$URL" ] || URL=$(gh pr create -R "$1" --base main --head "$2" --title "$3" --body "$4") || return 1; echo "$URL"; }
   # ready <clone> <its main before> <branch> <accepted commit> <pull request>
   ready() { frozen "$1" "$2" "$3" "$4" &&
     same "$(gh pr view "$5" --json state,isDraft,baseRefName,headRefOid --jq '"\(.state) \(.isDraft) \(.baseRefName) \(.headRefOid)"')" "OPEN false main $4" "$1: the pull request is open and is this commit" &&
     git -C "$1" fetch -q origin "pull/${5##*/}/merge" &&
     same "$(parents "$1" FETCH_HEAD)" "$2 $4" "$1: GitHub's trial merge joins exactly these two" &&
     same "$(tree "$1" FETCH_HEAD)" "$(tree "$1" "$4")" "$1: its files are the accepted ones"; }
   # merge <the same five>: looks once more, and merges only then
   merge() { ready "$@" && gh pr merge "$5" --merge --match-head-commit "$4"; }
   # merged <clone> <its main before> <accepted commit> <pull request> <name>: notes the merge under this name, then compares
   merged() { printf -v "$5" '%s' "$(gh pr view "$4" --json mergeCommit --jq '.mergeCommit.oid // ""')" && note "$5" && git -C "$1" fetch -q --prune origin &&
     same "$(sha "$1" origin/main)" "${!5}" "$1: main is this merge" &&
     same "$(parents "$1" origin/main)" "$2 $3" "$1: it joins exactly these two" &&
     same "$(tree "$1" origin/main)" "$(tree "$1" "$3")" "$1: main has the accepted files"; }
   # checks <accepted commit> <main before> <pull request>: the seven jobs of the website
   checks() { RUN=$(gh run list -R $WEB_REPO --workflow ci.yml --event pull_request --commit "$1" --json databaseId --jq '.[0].databaseId // ""') && [ -n "$RUN" ] || { echo "STOP  no run for this commit yet"; return 1; }
     gh run watch "$RUN" -R $WEB_REPO --interval 30 --exit-status > /dev/null || { echo "STOP  a job of run $RUN has failed, or GitHub does not answer"; return 1; }
     same "$(gh run view "$RUN" -R $WEB_REPO --json event,headSha,conclusion,jobs --jq '"\(.event) \(.headSha) \(.conclusion), \([.jobs[] | select(.conclusion == "success")] | length) of \(.jobs | length)"')" "pull_request $1 success, 7 of 7" "the seven jobs, for this commit" &&
     gh run view "$RUN" -R $WEB_REPO --log > jobs.log &&
     same "$(grep "HEAD is now at [0-9a-f]* Merge $1 into $2" jobs.log | cut -f1 | sort -u | wc -l | xargs)" 7 "each of them checked out this commit on this main" &&
     same "$(grep -o 'refs/remotes/pull/[0-9]*/merge' jobs.log | sort -u | xargs)" "refs/remotes/pull/${3##*/}/merge" "and did it for this pull request"; }
   # zips <commit, or site> <NEW or OLD>: the four ZIPs there are these
   zips() { N=0; BAD=0; for Z in cpi-web-scraper monte-carlo-retirement-simulator portfolio-rebalancer stock-data-dashboard-tool; do N=$((N + 1))
     same "$(if [ "$1" = site ]; then curl -fsS "https://elmatthe.github.io/projects/$Z.zip"; else git -C web show "$1:projects/$Z.zip"; fi | sha256sum | cut -c1-64)" "$(echo "$2" | cut -d' ' -f$N)" "$Z.zip" || BAD=1; done; return $BAD; }
   # earlier: what has to be true before the website is merged
   earlier() { same "$CPI_VERIFIED" "$CPI" "step 6 has passed for this commit" && git -C cpi fetch -q --prune origin &&
     same "$(sha cpi origin/main)" "$CPI_MERGE" "cpi: main is the merge of step 7" &&
     same "$(tree cpi origin/main)" "$(tree cpi "$CPI")" "cpi: main has the accepted files" && zips "$WEB" "$NEW"; }
   # deployed <commit>: waits for GitHub Pages, ten minutes at most
   deployed() { for i in $(seq 40); do BUILD=$(gh api repos/$WEB_REPO/pages/builds/latest --jq '.status + " " + .commit'); [ "$BUILD" = "built $1" ] && break; sleep 15; done
     same "$BUILD" "built $1" "the published site"; }
   # only_dates <commit> <commit>: between them only documents changed, and on the pages the date
   only_dates() { OTHER=$(git -C web diff --no-renames --name-only "$1" "$2" -- . ':(exclude)md-instructions' ':(exclude)_tools/*.md' ':(exclude)projects/CPI-Webscraper/md-instructions' ':(exclude,glob)projects/*.html') &&
     none "$OTHER" "web: only documents and pages changed" &&
     OTHER=$(git -C web diff --no-renames --summary "$1" "$2" -- ':(glob)projects/*.html') && none "$OTHER" "web: no page is new, gone or of another kind" &&
     OTHER=$(git -C web diff --no-renames -U0 "$1" "$2" -- ':(glob)projects/*.html') && none "$(echo "$OTHER" | grep '^[-+]' | grep -v '^--- a/\|^+++ b/\|^[-+]last_updated: [-0-9]*$')" "web: on the pages, only the date" &&
     same "$(git -C web grep -h '^last_updated: ' "$2" -- ':(glob)projects/*.html' | sort -u)" "last_updated: $(git -C web show -s --format=%cs "$WEB_MERGE")" "web: every page has the day of the publication"; }
   ```
   Then a new folder with a new copy of both. Choose a short path that Git does not track, such as `files/run-temp/` of this
   repository. This block is the only one that is run once.
   ```bash
   mkdir publish && cd publish && note WEB && git clone -q https://github.com/$CPI_REPO cpi && git clone -q https://github.com/$WEB_REPO web
   ```
   And the comparison with section 1:
   ```bash
   OTHER=$(gh pr list -R $CPI_REPO --json headRefName --jq ".[].headRefName | select(. != \"$CPI_BRANCH\")" && gh pr list -R $WEB_REPO --json headRefName --jq ".[].headRefName | select(. != \"$WEB_BRANCH\")") &&
   none "$OTHER" "no other pull request is open" && frozen cpi $CPI_WAS $CPI_BRANCH $CPI && frozen web $WEB_WAS $WEB_BRANCH $WEB && zips $WEB "$NEW"
   ```
6. **Verify the CPI candidate** in this new clone. The line `[verify] PASS` comes before the last one.
   ```bash
   git -C cpi switch -q --detach $CPI && ./cpi/Setup_and_Run-cpi-webscraper.bat --check-only &&
   cpi/.venv/Scripts/python -m pip install -q -r cpi/files/tests/requirements.txt && cpi/.venv/Scripts/python cpi/scripts/verify.py &&
   CPI_VERIFIED=$(sha cpi HEAD) && note CPI_VERIFIED
   ```
7. **Merge CPI first.** The website's copy names its source, so the source has to be there. Nothing is published by this.
   ```bash
   CPI_PR=$(open_pr $CPI_REPO $CPI_BRANCH "CPI Web Scraper 0.4.0" "See md-instructions/Changelog.md") && note CPI_PR
   ```
   GitHub needs some seconds to prepare the merge. Until then the next block says `couldn't find remote ref`.
   ```bash
   same "$CPI_VERIFIED" $CPI "step 6 has passed for this commit" && merge cpi $CPI_WAS $CPI_BRANCH $CPI "$CPI_PR"
   ```
8. **CPI `main` is the accepted candidate.**
   ```bash
   merged cpi $CPI_WAS $CPI "$CPI_PR" CPI_MERGE && CPI_LIVE=$CPI_MERGE && note CPI_LIVE
   ```
9. **Open the website's pull request.**
   ```bash
   earlier && frozen web $WEB_WAS $WEB_BRANCH $WEB &&
   WEB_PR=$(open_pr $WEB_REPO $WEB_BRANCH "Correct figures, and setup that repairs itself" "See _tools/RELEASE_NOTES.md") && note WEB_PR
   ```
10. **The seven jobs** pass, for this very commit on this very `main`. They take 7 to 15 minutes. If a job fails for a reason
    outside the code, `gh run rerun $RUN -R $WEB_REPO` repeats all seven; then this step again. (The check on GitHub's Macs is
    not one of them. It is only started by hand.)
    ```bash
    checks $WEB $WEB_WAS "$WEB_PR"
    ```
11. **GitHub's proposed merge** has exactly the accepted files.
    ```bash
    ready web $WEB_WAS $WEB_BRANCH $WEB "$WEB_PR"
    ```
12. **Merge the website. This publishes it.** The same command first looks once more at everything from step 6 to step 11.
    ```bash
    earlier && checks $WEB $WEB_WAS "$WEB_PR" && merge web $WEB_WAS $WEB_BRANCH $WEB "$WEB_PR"
    ```
    ```bash
    merged web $WEB_WAS $WEB "$WEB_PR" WEB_MERGE && LIVE=$WEB_MERGE && note LIVE
    ```
    If this last block says `STOP` although it was merged, somebody else was in the window: see section 8.
13. **The deployment** of exactly this commit. The last ones took about half a minute.
    ```bash
    deployed $LIVE
    ```
14. **The four published ZIPs,** ten minutes later: that long, old copies may still be served. Four times `OK`.
    ```bash
    zips site "$NEW"
    ```
15. **Look at the result.** The exclusive window may end here.
    - Every published file equals the build that was tested, apart from the site's address and compressed CSS (the agent has
      a script for it). F1, F2 and F4 are right, and the browser's console shows no error.
    - Live, with consent: F3.
    - The gateways are unchanged. Live, with consent, one look at each:
      `curl -fsS https://market-data-gateway.elmatthe.workers.dev/v1/health` says status `ok`, version 1.3.0,
      `keyless.enabled` true and `upstream.state` `ok`; `curl -fsS https://cpi-data-gateway.elmatthe.workers.dev/v1/health`
      says status `ok`. In the Cloudflare dashboard, which only the owner sees, the active versions are still `81fb581e…`
      and `a9d5162e…`.
16. **Closeout,** documents and dates only, CPI first again. On a branch `docs/closeout` made from each `origin/main`: the release
    date replaces "Unreleased" in the CPI changelog and "candidate, not released" in the release notes; `_tools/README.md`
    names CPI `main`; the copy of the CPI documents here is renewed; every page gets "Updated" with the day of step 12
    (`git -C web show -s --format=%cs $WEB_MERGE`); Handoff and the private tracker are completed. The ZIPs do not change.
    HOME-PC has no Git identity: run the first block of section 8 before committing. After the edit is committed in `cpi`:
    ```bash
    CPI_CLOSE=$(sha cpi HEAD) && note CPI_CLOSE && OTHER=$(git -C cpi diff --no-renames --name-only $CPI_MERGE $CPI_CLOSE -- . ':(exclude)md-instructions') &&
    none "$OTHER" "cpi: only documents changed" && git -C cpi push -q origin $CPI_CLOSE:refs/heads/docs/closeout &&
    CPI_CLOSE_PR=$(open_pr $CPI_REPO docs/closeout "CPI Web Scraper 0.4.0 is released" "Documents only") && note CPI_CLOSE_PR
    ```
    ```bash
    merge cpi $CPI_MERGE docs/closeout $CPI_CLOSE "$CPI_CLOSE_PR"
    ```
    ```bash
    merged cpi $CPI_MERGE $CPI_CLOSE "$CPI_CLOSE_PR" CPI_CLOSEOUT_MERGE && CPI_LIVE=$CPI_CLOSEOUT_MERGE && note CPI_LIVE
    ```
    And after the edit is committed in `web`, which is published by its merge as well:
    ```bash
    CLOSE=$(sha web HEAD) && note CLOSE && only_dates $WEB_MERGE $CLOSE && git -C web push -q origin $CLOSE:refs/heads/docs/closeout &&
    CLOSE_PR=$(open_pr $WEB_REPO docs/closeout "Release date" "Documents and dates only") && note CLOSE_PR
    ```
    ```bash
    only_dates $WEB_MERGE $CLOSE && checks $CLOSE $WEB_MERGE "$CLOSE_PR" && merge web $WEB_MERGE docs/closeout $CLOSE "$CLOSE_PR"
    ```
    ```bash
    merged web $WEB_MERGE $CLOSE "$CLOSE_PR" CLOSEOUT_MERGE && LIVE=$CLOSEOUT_MERGE && note LIVE && deployed $LIVE
    ```
    Ten minutes later, step 14 again: the ZIPs are still those of the accepted candidate.
17. **100%** only after planning's final approval.

## 8. How to go back

**When:** a download differs from section 1 after half an hour, or Defender removes it in Edge or Chrome; a page does not start
ten minutes after publication; F2 or F3 gives another result; or anything touches a user's workbook or key wrongly.

Going back adds commits; no history is rewritten, and no gateway is touched. It is done in the exclusive window, with the names
and the folder of section 7. The same commands serve before and after the closeout: they undo its merge too, once there is
one. A revert is a commit, and HOME-PC has no Git identity, so first:

```bash
export GIT_AUTHOR_NAME=Claude GIT_AUTHOR_EMAIL=noreply@anthropic.com GIT_COMMITTER_NAME=Claude GIT_COMMITTER_EMAIL=noreply@anthropic.com
```

- **The site does not build.** GitHub keeps showing the old one. Correct it or go back, without hurry.
- **Website.** A few minutes, and up to ten more until every browser has it. The first block makes the way back and compares it
  with the site as it was; it is not run again after the second.
  ```bash
  git -C web fetch -q --prune origin && same "$(sha web origin/main)" "$LIVE" "web: main is what this procedure published" &&
  git -C web switch -q -C rollback/website origin/main && git -C web revert -m 1 --no-edit $CLOSEOUT_MERGE $WEB_MERGE &&
  BACK=$(sha web HEAD) && same "$(tree web $BACK)" "$(tree web $WEB_WAS)" "web: the site as it was" && note BACK
  ```
  ```bash
  git -C web push -q origin $BACK:refs/heads/rollback/website &&
  BACK_PR=$(open_pr $WEB_REPO rollback/website "Back to the site of 2026-11-24" "Reverts $CLOSEOUT_MERGE $WEB_MERGE") && note BACK_PR
  ```
  The seven jobs are not waited for: the old version has tests that depend on today's date, so a red one says nothing.
  ```bash
  merge web $LIVE rollback/website $BACK "$BACK_PR"
  ```
  ```bash
  merged web $LIVE $BACK "$BACK_PR" BACK_MERGE && deployed $BACK_MERGE
  ```
  Ten minutes later `zips site "$OLD"` says four times `OK`. The files are then the old ones:

  | File | Bytes | SHA-256 |
  |---|---|---|
  | `cpi-web-scraper.zip` | 222,453 | `74e4a5de668c949fe165c321f7e146cf72c9ef0add2ad3e07bad36cf04b977bd` |
  | `monte-carlo-retirement-simulator.zip` | 42,624 | `5b190286a0c9f6aa39fb0f0f71527326e3c789f6ae60920e21bc1e9a1a14397c` |
  | `portfolio-rebalancer.zip` | 106,428 | `cb2b64193826c6f0cb21f273a3b7dce5c027a8c9d307cc810bd5f335557c8b67` |
  | `stock-data-dashboard-tool.zip` | 109,622 | `030f08e15d3480a7b8d98f2d91026658f27a549edb38b79e01640515d726d883` |

  **If something else has reached `main`,** the first line says `STOP`, and these commands do not fit: look at that change first.
  To keep it, undo every merge of this procedure on top of it, the newest first:
  `git -C web revert -m 1 --no-edit $CLOSEOUT_MERGE $WEB_MERGE`. (`notes.sh` has both names, also when the comparison after a
  merge has failed.) `git -C web diff --stat $WEB_WAS HEAD` must then show the other change and nothing else.
- **CPI.** Only if the program itself is wrong; the website does not depend on it. In a new clone, because a revert
  overwrites the `config.toml` of the clone it is made in. The file is kept out of the result: with it in, the next pull
  would overwrite a saved key.
  ```bash
  git clone -q https://github.com/$CPI_REPO cpi-back && same "$(sha cpi-back origin/main)" "$CPI_LIVE" "cpi: main is what this procedure merged" &&
  git -C cpi-back switch -q -c rollback/cpi && git -C cpi-back revert -m 1 --no-commit $CPI_CLOSEOUT_MERGE $CPI_MERGE &&
  git -C cpi-back rm -q --cached config.toml && git -C cpi-back commit -q -m "Back to 0.3.0; config.toml stays untracked" &&
  CPI_BACK=$(sha cpi-back HEAD) && same "$(git -C cpi-back diff --name-only $CPI_WAS $CPI_BACK)" config.toml "cpi: 0.3.0, only config.toml is not tracked" && note CPI_BACK
  ```
  ```bash
  git -C cpi-back push -q origin $CPI_BACK:refs/heads/rollback/cpi &&
  CPI_BACK_PR=$(open_pr $CPI_REPO rollback/cpi "Back to 0.3.0" "Reverts $CPI_CLOSEOUT_MERGE $CPI_MERGE") && note CPI_BACK_PR
  ```
  ```bash
  merge cpi-back $CPI_LIVE rollback/cpi $CPI_BACK "$CPI_BACK_PR"
  ```
  ```bash
  merged cpi-back $CPI_LIVE $CPI_BACK "$CPI_BACK_PR" CPI_BACK_MERGE
  ```
  A clone in which a key was saved pulls this as it pulls the update: Decisions #014 of that repository.
- **Only Yahoo Finance is wrong.** No way back is needed. One line in `_data/market_data.yml` (`gateway: ""`) switches it off on
  both pages, and they say so. That is a change of its own, with a go-ahead of its own. The gateways are not part of this
  procedure in either direction: nothing is deployed there, so there is nothing to undo.
- **Users.** Remembered keys and the source order in their browsers survive both directions. (Holdings and results are never
  stored; a user keeps them by exporting.) Programs already downloaded keep working, old and new.
- **Publishing again later.** Merging the same branch again does nothing after a rollback. Revert the revert, add the
  correction, and start at step 1 with the new commits of both `main`s.
