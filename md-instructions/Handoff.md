# Handoff - P04-B-VERIFY: acceptance tests by the agent, notes on Smart App Control (2026-12-26)

Snapshot: Claude Code on HOME-PC, branch `fix/pre-ui-functional-remediation`, starting from P04-B `838fbda`.
Resolve this commit's SHA with Git. **Not merged, not released, not deployed.** Publication is not authorized, and UI/UX
work has not started.

- **Stops the publication: Microsoft Defender removes three of the four new downloads in Edge and Chrome** (CPI, Monte Carlo,
  Stock), today's published ones not. Probably a false alarm; only Microsoft can say so. `Release-Candidate.md`, sections 3 and 6.
- Accepted by planning: P00; P01 to P04-A with their corrections as qualified passes; the revisions of P04-B. Accepted progress
  stays at 85%: 83 of the 91 audit findings; eight are deferred, no other is open. P04-B-VERIFY waits for planning's review;
  P04-C (publication and closeout) is pending.
- The owner has handed all acceptance tests to the agent. The result of each step: `Release-Candidate.md`, section 5. Not done:
  every live source, a real FRED key, and everything that needs a person at a Mac.
- Changed since `838fbda`: the four setup guides and the four tool pages say that Windows 11 with Smart App Control turned on
  blocks the starters (`_includes/smart-app-control.html`, tested in `pages.test.js`); an outdated half sentence in the CPI
  guide is gone; one more step in the by-hand Mac check; a longer wait in two gateway tests; the criteria for later desktop
  work; these documents. **All four ZIPs, every figure, script, date, gateway and setting, and the CPI repository are unchanged.**
- Why each was decided this way: Decisions, 2026-12-26 (P04-B-VERIFY).
- Last verification (HOME-PC, Windows 11): JavaScript 527, shared Python 653, 11 browser suites with 989 checks passed.
  On GitHub's Macs (macOS 26.7 and 15.8) macOS stops the three downloaded launchers with the message that the checklist expects and
  then offers "Open Anyway"; everything else there is P04-B's run.
  CI runs on this branch by hand (`gh workflow run ci.yml --ref fix/pre-ui-functional-remediation`).

Next action: someone with a Microsoft account submits the three files to Microsoft (the text is prepared), and planning reviews this
candidate. The owner confirms the security step that the private tracker names, and says whether live sources may be asked.
After all of that, and only with an explicit go-ahead: `Release-Candidate.md`, section 7. Until then no merge, tag, release,
deployment or UI work, and no further commit on either branch without a new review.

---

Earlier handoff (superseded above):
# Handoff - P04-B: security update, final candidate, owner's acceptance prepared (2026-12-26)

Snapshot: Claude Code on HOME-PC, branch `fix/pre-ui-functional-remediation`, starting from P04-A `64a14a6`.
Resolve this commit's SHA with Git. **Not merged, not released, not deployed.** Publication is not authorized, and UI/UX
work has not started.

- Accepted by planning: P00; P01, P01-R1, P02, P02-R1, P03, P03-R1 and P04-A as qualified passes. Accepted progress stays
  at 85%: 83 of the 91 audit findings; eight are deferred, no other is open. P04-B is executing and waits for its review;
  P04-C (publication and closeout) is pending.
- Everything about the candidate is in `Release-Candidate.md`: revisions and files, what was checked and by whom, the
  owner's checklist, what stays open, the order of publication and the way back.
- Changed since `64a14a6`: the Stock program pins Pillow 13.0.0, so its ZIP is new (the other three are byte-identical); a test
  that the programs pin one version of a package; `.github/workflows/macos-check.yml` with `_tools/tests/native_programs.py`
  and `native_drive/`, started by hand only; two launcher tests that did not work with Python 3.11; these documents. In CPI
  only `scripts/verify.py` changed (`elmatthe/CPI-Webscraper` `f75ed41`, copied here): it knows a FRED key by its form. No
  page, figure, other program, provider, gateway or setting changed.
- Why each was decided this way: Decisions, 2026-12-26 (P04-B).
- Eight findings stay deferred with unchanged criteria: `Open-Acceptance-Criteria.md`. New there: display scaling, for the
  desktop programs.
- Not done: any live source; what a person sees on a Mac, Finder and Gatekeeper; an Intel Mac; a share on another computer.
- Last verification (HOME-PC, Windows 11): JavaScript 527, shared Python 653, Stock 318, Rebalancer 57, Monte Carlo 70,
  CPI 308 passed. On GitHub's Macs the three programs set themselves up, calculate and export from their ZIPs: macOS 26 with
  Python 3.14 and with Homebrew's 3.13, macOS 15 with 3.11, both with the setup and repair tests. CI runs on this branch by hand
  (`gh workflow run ci.yml --ref fix/pre-ui-functional-remediation`), and so does the Mac check (`macos-check.yml`).

Next action: planning reviews this candidate. The owner goes through `Release-Candidate.md`, section 5, A to E, and confirms the
security step that the private tracker names. After all of that, and only with an explicit go-ahead: section 7. Until then
no merge, tag, release, deployment or UI work, and no further commit on either branch without a new review.

---

Earlier handoff (superseded above):
# Handoff - P04-A: release candidate, ready for review and for the owner (2026-12-26)

Snapshot: Claude Code on HOME-PC, branch `fix/pre-ui-functional-remediation`, starting from P03-R1 `b10db26`.
Resolve this commit's SHA with Git. **Not merged, not released, not deployed.** Publication is not authorized, and UI/UX
work has not started.

- Accepted by planning: P00; P01, P01-R1, P02, P02-R1, P03 and P03-R1 as qualified passes. Accepted progress is
  85%: 83 of the 91 audit findings. P04 is pending, and its acceptance comes with publication and closeout.
- Everything about the candidate is in `Release-Candidate.md`: revisions and files, what was checked and by whom, the
  owner's checklist, what stays open, the order of publication and the way back.
- Changed since `b10db26`: only the CPI configuration files. `config.example.toml` is the tracked example, `config.toml`
  is ignored and no longer tracked; `scripts/verify.py` also looks at what is staged; the tests run in a new clone
  (`elmatthe/CPI-Webscraper` `93a6aaa`, Decisions #014 there, copied here). No program, page, figure, gateway, provider or
  setting changed, and no ZIP was rebuilt.
- Why each was decided this way: Decisions, 2026-12-26 (P04-A).
- Eight findings stay deferred with unchanged criteria: `Open-Acceptance-Criteria.md`. One criterion is proposed for the
  redesign, on 125% and 150% display scaling (`Release-Candidate.md`, section 6).
- Not done: macOS, any live source, a share on another computer, Windows' and macOS' warnings about downloaded files.
- Last verification (HOME-PC, Windows 11): JavaScript 527, shared Python 652, Stock 318, Rebalancer 57, Monte Carlo 70,
  CPI 306 (canonical and copy; with its 7 opt-in tests on, the real-Excel file passes 10 of 10 on each workbook);
  11 browser suites, 941 checks; the four programs started, used and closed from freshly extracted ZIPs. CI runs on
  this branch by hand (`gh workflow run ci.yml --ref fix/pre-ui-functional-remediation`).

Next action: planning reviews this candidate, and the owner goes through `Release-Candidate.md`, section 5. After both, and
only with an explicit go-ahead: section 7. Until then no merge, tag, release, deployment or UI work, and no further commit
on either branch without a new review.

---

Earlier handoff (superseded above):
# Handoff - P03-R1: two corrections from the review of P03 (2026-12-26)

Snapshot: Claude Code on HOME-PC, branch `fix/pre-ui-functional-remediation`, starting from P03
`ddf2fd7`. Resolve this commit's SHA with Git. Not merged, not released, not deployed; the ZIPs here
are candidates.

- P00, P01, P01-R1, P02 and P02-R1 are accepted. P03 is implemented; its independent review reproduced
  two remaining cases. Both are corrected here with regressions and await that review. Do not count P03
  or P03-R1 as accepted before it. Accepted progress stays at 70%: 38 of the 91 findings.
  - P03-R1-01 (of MC-04 and TST-06): whether a retirement balance is above $0 is decided exactly, without an
    allowance (`engine.js`, `core.py`). $500 left after a withdrawal of a trillion is success; exactly $0
    is ruin at any size.
  - P03-R1-02 (of MDW-03): official rates that an earlier version saved in the browser are not used after an
    update (`fx.js`, the name `latest.v2`; the old ones are removed in `index.js`). Web only: the
    desktop programs save no exchange rate.
- Why each was decided this way: Decisions, 2026-12-26 (P03-R1). Method and limits:
  `CALCULATION_METHODOLOGY.md`, section 3, and `MARKET_DATA.md`, section 0.3.
- Eight findings stay open on purpose, with unchanged criteria: `Open-Acceptance-Criteria.md`.
- Only `monte-carlo-retirement-simulator.zip` was rebuilt; the other three are byte-identical to P03.
- CPI is unchanged: `elmatthe/CPI-Webscraper`, branch `fix/pre-ui-cpi-data-integrity`, revision `15c7727`.
- No gateway, provider, provider order, hosting or design changed. Bank answers were synthetic; no live
  provider was asked. macOS not exercised.
- Known limits: the draws of page and desktop can differ in their last digit, so a balance within about
  10^-15 of the withdrawal could in theory be decided differently. If no bank answers on the first visit
  after the update, there are no rates until one does or the user types them. Seen and not changed:
  the Date column of Stock's workbook, half cents, a folder named `%VAR%` (Decisions).
- Last verification (HOME-PC, Windows 11): JavaScript 527, shared Python 652, Stock 304, Rebalancer 50,
  Monte Carlo 67, CPI 292 (its 7 opt-in tests with real Excel were not run, nothing there changed);
  window tests 14, 7, 3 and 10; 11 browser suites on the strict Jekyll build, 941 checks. The program
  from the rebuilt ZIP passes its own tests. Each term of the new rounding limit has a test that fails
  without it. CI runs on this branch by hand (`gh workflow run ci.yml --ref fix/pre-ui-functional-remediation`).

Next action: independent planning review of P03 with P03-R1. Do not merge, release, deploy or start P04
or UI work before it.

---

Earlier handoff (superseded above):
# Handoff - P03: remaining functional corrections, launchers and release reliability (2026-12-25)

Snapshot: Claude Code on HOME-PC, branch `fix/pre-ui-functional-remediation`, starting from P02-R1
`6a7df53`. Resolve this commit's SHA with Git. Not merged, not released, not deployed; the ZIPs here
are candidates.

- P00, P01, P01-R1, P02 and P02-R1 are accepted (qualified pass; Decisions, 2026-12-25). Accepted
  progress is 70%: 38 of the 91 audit findings. P03 is implemented and awaits independent planning
  review; do not count it as accepted before that.
- P03 has 45 findings. All have a correction or, for the test gaps, a test: DSK-01 to 09, CPI-05;
  MDD-02 to 07, 09, 10; MDW-03 to 07; MC-01 to 05; RB-03, 06, 08, 10; SD-06, 07, 09, 11; SW-05, 07;
  SEC-03; TST-06; TSTB-03, 04, 07, 08, 09. Why each was decided this way: Decisions, 2026-12-25 (P03).
- Eight stay open on purpose, with the criteria that close them, in `Open-Acceptance-Criteria.md`:
  WEB-02, WRB-02, WRB-04, WRB-07, WRB-08 (and the Stock page's "Price files" field) for the redesign;
  GW-01, GW-02, GWC-02 for gateway maintenance.
- Figures users will see change: Stock horizons start one session earlier (the close before their first
  day; YTD from the last close of the year before); 99.96% instead of 100.0% when paths failed; a plan
  that ends at exactly $0 fails; a desktop week or month cut by the end date is left out; all official
  rates of a Rebalancer plan are of one bank and one day, and expire after seven days.
- CPI: the source of truth is `elmatthe/CPI-Webscraper`, branch `fix/pre-ui-cpi-data-integrity`,
  revision `15c7727`; the copy here is identical except for the root `config.toml` and the public
  workbook. Its `main` is still v0.3.0. Its `scripts/verify.py` reports one point for the owner: the
  root `config.toml` is tracked (blank template, never held a key).
- New modules: `official-rates.js` / `official_rates.py` (Rebalancer), `contract.py` (shared).
  New tests: `test_launcher_repair.py`, `test_packaging.py`, `test_fx_latest.py`,
  `test_market_data_robustness.py`, `official-rates`, `source-robustness`, `horizon-base` and
  `chart-library` unit tests, `test_completed_periods.py` (Stock), `test_official_rates.py` (Rebalancer).
- No gateway, provider, provider order, hosting or design changed. macOS and live providers not
  exercised; the network path was `\\localhost\C$` on this PC, not another computer's share.
- Last verification (HOME-PC, Windows 11): JavaScript 519, shared Python 637, Stock 304, Rebalancer 50,
  Monte Carlo 59, CPI 292 (canonical and copy; 7 opt-in tests run separately with real Excel); window
  tests 14, 7, 3 and 10; 11 browser suites on the strict Jekyll build, 933 checks; Workers runtime 53;
  48 launcher cases and real first starts of all four programs from freshly extracted ZIPs. CI runs
  on this branch by hand (`gh workflow run ci.yml --ref fix/pre-ui-functional-remediation`).

Next action: independent planning review of P03. Do not merge, release, deploy or start P04 or UI
work before it.

---

Earlier handoff (superseded above):
# Handoff - P02-R1: three corrections from the review of P02 (2026-12-25)

Snapshot: Claude Code on HOME-PC, branch `fix/pre-ui-functional-remediation`, starting from P02
`02e712e`. Resolve this commit's SHA with Git. Not merged, not released, not deployed; the ZIPs here
are candidates.

- P00, P01 and P01-R1 are accepted. P02 is implemented; its independent review reproduced three
  remaining cases. All three are corrected here with regressions and await that review. Do not count
  P02 as accepted before it. Accepted progress stays at 30%; the 91 findings are unchanged.
  - RB-01: what a Rebalancer plan costs is decided in exact decimals (`engine.js`, `core.py`);
    amounts of 10 trillion or more are refused.
  - WSW-02: 1D needs two sessions in a row; a return not shown to be the latest session's is marked on
    the page and in the exports (`analytics.js`, new `market-data/holidays.js`). Web only: the desktop
    Stock tool has no 1D horizon.
  - CPI-02: a month end needs a value for its last day; a later value is not enough
    (`cpi/engine.js`, `data_sources.py`). New blank "Last day missing" beside "Not final yet".
- Why each was decided this way: Decisions, 2026-12-25 (P02-R1).
- CPI: the source of truth is `elmatthe/CPI-Webscraper`, branch `fix/pre-ui-cpi-data-integrity`,
  revision `3497045`; the copy here is identical except for the root `config.toml` and the public
  workbook. Its `main` is still v0.3.0.
- No gateway, provider, provider order, hosting or design changed. FRED's public CSV histories were read
  once to check the month-end rule; no gateway or key was used. macOS not exercised.
- Last verification (HOME-PC, Windows 11): JavaScript 480, shared Python 368, Stock 287, Rebalancer 43,
  Monte Carlo 48, CPI 283 (canonical and copy); real Excel on copies of both workbooks; 11 browser
  suites on the strict Jekyll build. CI runs on this branch by hand (`gh workflow run ci.yml`).
- Known limits: an unscheduled closure in New York or Toronto leaves securities out of 1D until two later
  sessions exist; on other exchanges every weekday without a price is marked as not confirmed.
- Seen, not changed (layout, also on `main`): the Stock page's "Price files" field is wider than a 360 px
  phone with wider fonts than Windows' (5 px with Arial), so the page scrolls sideways there. For the UI phase.
- Remaining after P02: launcher fixes, Monte Carlo edge cases, gateway findings, presentation and
  documentation findings (later phases).

Next action: independent planning review of P02 with P02-R1. Do not merge, release, deploy or start P03
or UI work before it.

---

Earlier handoff (superseded above):
# Handoff - P02: financial correctness on the web and in the shared code (2026-12-25)

Snapshot: Claude Code on HOME-PC, branch `fix/pre-ui-functional-remediation`, starting from P01-R1
`e1a8902`. Resolve this commit's SHA with Git. Not merged, not released, not deployed; the ZIPs here
are candidates.

- P00, P01 and P01-R1 are accepted (Decisions, 2026-12-25). P02 is implemented and awaits independent
  planning review; do not count it as accepted before that.
- Implemented with regression tests: MDW-01, MDW-02, TSTB-06, SW-01, SW-02, SW-04, WSW-02, CPI-02,
  CPI-03, WEB-01, RB-01, RB-02, RB-04, and TST-01, 02, 03, 05. Directly related: RB-07, RB-09, WRB-09,
  WEB-03 and a test for TSTB-01 (TSTB-05 was covered already). Documents: MDW-08, CPI-07. In part:
  MDD-09, MDW-03, MDD-04, DSK-07. CSV exports of the Rebalancer and of the web apps follow the
  accepted Stock rule.
- CPI: the source of truth is `elmatthe/CPI-Webscraper`, branch `fix/pre-ui-cpi-data-integrity`,
  revision `d4fcf51`; the copy here is identical except for the root `config.toml` and the public
  workbook. Its `main` is still v0.3.0.
- New modules: `sessions`, `spacing` (JavaScript and Python), `spreadsheet_text.py`,
  `holdings-file.js` / `holdings_file.py`. New browser suites (in CI): `stock-files`,
  `cpi-coverage`, `rebalancer-inputs`.
- Behaviour users will notice: figures left out with a reason where data has holes; "Not final yet"
  for last month's end in the CPI tool during the first days of a month; holdings files over 50 rows
  and ambiguous numbers are refused.
- No gateway, provider, provider order or hosting changed. No live provider was contacted. macOS not
  exercised.
- Last verification (HOME-PC, Windows 11): JavaScript 458, shared Python 351, Stock 287, Rebalancer 42,
  Monte Carlo 48, CPI 266 (canonical and copy) plus 6 real-Excel tests on each, Workers runtime 53; 11
  browser suites with 884 checks on the strict Jekyll build; the Stock, Rebalancer and CPI windows
  driven with real mouse and keyboard. CI runs on this branch by hand (`gh workflow run ci.yml`).
- Remaining after P02: launcher fixes, Monte Carlo edge cases, gateway findings, presentation and
  documentation findings (later phases).

(Its next action is replaced by the one above.)

---

Earlier handoff (superseded above):
# Handoff - P01-R1: desktop spreadsheet integrity and export security (2026-12-25)

Snapshot: Claude Code on HOME-PC, branch `fix/pre-ui-functional-remediation`, starting from P01
`850a64f`. Resolve this commit's SHA with Git. Not merged, not released, not deployed; the ZIPs here
are candidates.

- P00 is accepted. P01 is implemented, pending final planning acceptance; its review asked for two
  corrections, both implemented here and awaiting independent planning review (Decisions, 2026-12-25):
  - R1-01: text in the CPI raw sheet, and configured headers, stay exactly the same text;
  - R1-02: Stock's desktop CSV files start no formula with `;`, tab or text-import reading either.
- CPI: the source of truth is `elmatthe/CPI-Webscraper`, branch `fix/pre-ui-cpi-data-integrity`,
  revision `995e6b2`; the copy here is identical except for the root `config.toml` and the public
  workbook. Its `main` is still v0.3.0.
- Desktop only: no change to the web applications, the gateways, the providers or any formula of the
  calculation engines. macOS not exercised. No live provider was contacted.

Next action: independent planning review of P01-R1 and P01. Do not merge, release or start P02
before it.

---

Earlier handoff (superseded above):
# Handoff - Pre-UI remediation P01: desktop data integrity and security (2026-12-24)

Snapshot: Claude Code on HOME-PC, branch `fix/pre-ui-functional-remediation`, starting from P00
`e5b0a56` (CI 7/7). PR 46 is merged (`41cc0eb`, `main`) and gateway 1.3.0 is live. Resolve this
commit's SHA with Git. Not merged, not released, not deployed; the ZIPs here are candidates.

- Implemented, awaiting independent planning review: MDD-01, MDD-08, SD-01 to SD-05, SD-10,
  SEC-02, CPI-01, CPI-04, CPI-06 (Decisions, 2026-12-24). Desktop applications only: no change to
  the web applications' JavaScript, the gateways or the calculation engines' formulas.
- CPI: the source of truth is `elmatthe/CPI-Webscraper`, branch `fix/pre-ui-cpi-data-integrity`,
  revision `3d12edd`; the copy here is identical except for the root `config.toml` and the
  public workbook. Its `main` is still v0.3.0.
- Behaviour users will notice: Stock's offline files with `01/31/2024` dates, `"1,234"` numbers or
  two currencies in one ticker are refused; a partly covered period says "Partial".
- Found and not fixed (outside P01): Decisions, last item; a comparison in which no ticker can
  be converted ends with an unhelpful message.
- macOS not exercised. No live provider was contacted.

Next action: independent planning review of P01. Do not merge, release or start P02 before it.

---

Earlier handoff (superseded above):
# Handoff - PR 46 release: M1, M3 transition, CPI gateway (2026-11-24)

Snapshot: Claude Code on HOME-PC, branch `claude/loving-brown-48hctl`, starting checkpoint
`94538905615f136b8e1ca626c2563d68b7af7d16` (CI green). Resolve this commit's SHA with Git.

- M1 implemented: the coordinator enforces its own deployment's activation at entry and before
  admission (unit + real workerd regressions; both checks mutation-verified).
- M3: transition procedure in the gateway README ("First deployment of 1.3.0"), executed with
  the owner's GO on 2026-11-24 from `6678c95` (CI 7/7): 1.1.0 off 02:35:54 UTC, 1.3.0 off
  02:49:48 (class created), on 03:06:51 (version `81fb581e`). Health ok; capped smoke 4 Yahoo
  requests, all correct. Source-off fallback: `npx wrangler@4 deploy --env=""` (README).
- CPI gateway deployed (`https://cpi-data-gateway.elmatthe.workers.dev`, version `a9d5162e`),
  verified with a made-up key (`key_rejected`); configured in `_data/tool_projects.yml`. A
  valid-key test is the owner's (on the live page).
- Unchanged and not release defects: M2, Q1, L1, L3a.

- Release gate on `6678c95` (`-NoOsInput`): all steps PASS; tracked browser suites 781/0 rerun
  on a free port (a stale server on 4110 had served an old build). Real mouse/keyboard desktop
  step not rerun: no desktop code changed since its last PASS at `d46b74e`. macOS not exercised.

Next action: merge PR 46 into main, verify GitHub Pages, the four public pages and ZIPs. Then
the separate UI/UX project.

---

Earlier handoff (superseded above):
# Handoff - PR 46 final financial parity fixes (2026-11-23)

Snapshot: Claude Code on HOME-PC, branch `claude/loving-brown-48hctl`, starting checkpoint
`d46b74e70828670c5036c507c61f1618fb394766`. Application-only; no gateway change. Resolve this
commit's SHA with Git. Not merged, not deployed.

- Stock desktop: correlation, beta, regression and rolling correlation pair returns only over
  identical intervals, as the web (`compute_interval_returns`); historical FX falls back to the
  ECB (shared `official_fx_history`, one source per comparison, attribution in log and Excel);
  Log-returns Sharpe/alpha use ln(1 + rf). Web/desktop parity tests on cross-market holiday and
  ECB fixtures.
- Rebalancer (web and desktop): sub-cent budget / sell-proceeds excess is now scaled away.
- New tracked suite `_tools/tests/browser/exports.test.js` (CI step added): every export file of
  the four web apps read back and recomputed; no export defect found.
- Unchanged: Monte Carlo sample counts differ by platform (seeded parity already tested); M1,
  M2, M3, Q1, L1 open; L3a accepted; gateway 1.3.0 undeployed.

Next action: final release preparation (M1/M3 gateway deployment protections). Do not merge,
deploy or activate without the owner.

---

Earlier application-fixes handoff (superseded above):
# Handoff - PR 46 application correctness fixes (2026-11-23)

Snapshot: Claude Code on HOME-PC, branch `claude/loving-brown-48hctl`, starting checkpoint M4
`a23c06878991437cf161af2fd2f32736a1afd6e3`. Application-only checkpoint; no gateway change. Resolve
this commit's SHA with Git. Not merged, not deployed.

- CPI: the opt-in real-Excel regression failure (R3) was the test's exact cached-value assumption
  against the uncalculated public copy; writes preserve the real canonical workbook (CPI Decisions
  #007). Fixed: the public workbook lost chart 1's legend customizations on its first Excel save
  (chart caches are now kept empty); a rejected Excel automation call (busy, or Microsoft 365's
  privacy prompt) ended in a raw COM error and left a hidden EXCEL.EXE; validation used a different
  "today" than the clamp. Reopening a written workbook recalculates it (verified, real Excel).
- Monte Carlo: the gate XFAIL was a real silent failure (unreadable target workbook); fixed. CSV
  number text now matches the web exactly.
- Rebalancer: negative shares/targets produced plans selling more than held (web and desktop);
  now withheld. Desktop FX dialog no longer relabels unedited rates as user-entered.
- Stock (desktop): first price on a Bank of Canada holiday dropped; offline ZAc/ILA CSVs not
  converted. Both fixed.
- Reported, not fixed (design/owner decisions): desktop correlation/beta pairs returns by end date
  across different holiday calendars (web pairs identical intervals); desktop has no ECB fallback
  for historical FX; sample run counts differ between web and desktop Monte Carlo.
- Open, unchanged: M1, M2, M3, Q1, L1; L3a accepted; gateway 1.3.0 undeployed.

Next action: owner review of the application fixes; then the release checkpoint (M1/M3
prerequisites) and UI/UX work. Do not merge, mark ready, deploy or activate without the owner.

---

Earlier M4 handoff (superseded above):
# Handoff - PR 46 M4 incident-bound approval (2026-11-23)

Snapshot: Claude Code on HOME-PC, branch `claude/loving-brown-48hctl`, starting checkpoint
R7 `3a8b90b19d9cf4e82252ed913f446db6b7deb089` (independent R7 review: QUALIFIED; L3a accepted).
This handoff accompanies the M4 commits; resolve the SHA with Git. M4 is implemented and tested;
the independent Codex review was stopped twice by the provider's content filter before a verdict
(its partial run found two defects, both fixed). Details in the private M4 report. Not deployed.

- M4 fixed: an approval (`UPSTREAM_INCIDENT_APPROVAL = g<generation>-<nonce>`) clears only the
  current incident, once, at the object's start, with the source off; any scope change
  rotates the nonce; `UPSTREAM_REACTIVATION_ID` is ignored. Health reads never write.
  Owner recovery via Data Studio `SELECT` queries (gateway README, "Incidents and the owner's
  approval"). Decision record: `Decisions.md` 2026-11-23 M4.
- Deployment prerequisite (owner): delete any `UPSTREAM_REACTIVATION_ID` from the live Worker
  with the first deployment of this version.
- Open, unchanged: M1, M2, M3, Q1, L1; L3a (accepted). CPI workbook preservation unchanged.

Next action: owner review of PR 46 and the release priorities for the four applications. Do
not merge, mark ready, deploy or activate without the owner.

---

Earlier R7 handoff (superseded by M4 above):
# Handoff - PR 46 R7 stabilization after the qualified R6 review (2026-11-23)

Snapshot: Claude Code on HOME-PC, branch `claude/loving-brown-48hctl`, starting checkpoint
R6 `f017726e1b0d7ea5da73837f99b70eb001b62340`. **R7 READY FOR INDEPENDENT REVIEW** once its
gate and CI results are recorded in the private R7 report. This handoff accompanies the R7
commit; resolve its SHA with Git. R7 is not independently accepted.

- Independent R6 review (Codex): **QUALIFIED**; H1, H2, M5 and the Monday regression pass.
- L3 (Low), fixed: `cooldown_started` / `source_reactivated` are logged only after
  `storage.sync()` confirms the commit, not when the SQL statement returns. A refused
  confirmation ends the instance (admits and writes nothing more). Real workerd regression:
  Codex's deferred-foreign-key commit failure, for a stop and a halt, across a full
  persisted restart (fails on R6, passes on R7); unit cases for rollback, never-settling and
  out-of-order acknowledgements, recovery and a rolled-back reactivation.
- L5 (Low), fixed: an oversize HTTP 200 cancels the rest of its body without waiting;
  regressions for a cancellation that never settles, rejects or throws, at the exact cap.
- L6 (Low), fixed: the calendar test pins 1 and 4 sessions as literals; a 4 -> 5 or 4 -> 3
  threshold mutation now fails it. Production freshness code unchanged.
- Open, owner decision, not changed: M4 (incident-bound reactivation, proposed privately),
  M1, M2, M3, Q1, L1. CPI workbook preservation unchanged.
- Verification and exact-SHA CI: recorded in the private R7 report.

Next action: fresh independent review of the pushed R7 SHA (deferred-commit logging, the
never-settling cancellation, the threshold mutation), then the owner's M4 decision. Do not
merge, mark ready, deploy or activate.

---

Earlier R6 handoff (superseded by R7 above):

# Handoff - PR 46 R6 stabilization after the qualified R5 review (2026-11-23)

Snapshot: Claude Code on HOME-PC, branch `claude/loving-brown-48hctl`, starting checkpoint
R5 `d3fd9ec770bc628abbc140b52b74ae3ef56b8f01`. **R6 READY FOR INDEPENDENT REVIEW.** This
handoff accompanies the R6 commit; resolve its SHA with Git. R6 is not independently accepted.

- Independent R5 review (Codex): **QUALIFIED**; H1 and H2 confirmed fixed, no Critical/High.
- M5 (owner decision): an HTTP 200 status alone is not a completed outcome. A 200 whose body
  is interrupted, times out or is cancelled keeps its marker and quarantines, needing owner
  reconciliation and reactivation. R5 finalized the interrupted case; that is now quarantined
  too (one expression in `start()`; the R5 test asserting finalization was replaced).
  Refusal statuses, complete 200s and the 2 MiB cap are unchanged. Unit + real workerd tests
  (real socket) for interrupted, timed out and cancelled bodies, plus complete-body controls.
- L3: `cooldown_started` is logged only after its SQLite write succeeds; a failed write logs
  `cooldown_not_persisted`. Unit + real workerd (logs read from workerd, SQLite trigger fault).
- L4: README no longer says a timed-out place is reclaimed; the lifecycle section states the
  R6 contract and its operational cost.
- Pre-existing, not R5: the `sources.test.js` stale-price case failed every Monday (two
  calendar days before a Monday is Friday's current close). The fixture gained
  `staleSessions`; the browser case runs on a simulated Monday and Tuesday with a Monday
  weekend control; `unit/price-freshness-calendar.test.mjs` covers every weekday, four time
  zones and three market closures. No production code changed for it.
- `wrangler deploy --dry-run` passes for both configurations on HOME-PC; the review's failure
  was its sandbox denying reads above the workspace.
- Open, owner decision: M4 (an incident-bound reactivation design is proposed privately for
  the next phase, not implemented), M1, M2, M3, Q1. CPI workbook preservation unchanged.
- Verification and exact-SHA CI: recorded in the private R6 report.

Next action: independent review of the pushed R6 SHA (M5 boundary, L3 logs, the Monday
fixture), then the owner's M4 design decision. Do not merge, mark ready, deploy or activate.

---

Earlier R5 handoff (superseded by R6 above):

# Handoff - PR 46 R5 transport-loss remediation (2026-11-23)

Snapshot: Claude Code on HOME-PC, branch `claude/loving-brown-48hctl`, starting checkpoint
R4 `d025510e24656df85ff1a75ecb1c556d04aba5b8`. **R5 READY FOR FRESH INDEPENDENT REVIEW.**
This handoff accompanies the R5 commit; resolve its SHA with Git. R5 is not independently
accepted, and it invalidates the R4 review as acceptance evidence for the new head.

- Independent R4 review (Codex): **FAIL**. Its session ended on a provider content filter
  before writing its report; the verdict and findings were recovered verbatim from the
  session transcript and are kept privately with the review evidence.
- H2 (High), fixed: a connection closed before HTTP headers was finalized as ordinary
  unavailability; the marker was removed and, after a restart, another isolate reached the
  source. Reproduced independently in real workerd (3 upstream calls; 1 is safe). Now any
  `fetch()` rejection with no response keeps its marker, answers `busy` and quarantines,
  as a timeout does; a body lost after an observed status still finalizes that status.
  Regressions: unit (`upstream-coordinator`, `market-gateway`) and real workerd (persisted
  restart, 40-day clock, health, three isolates). Two old tests that encoded the unsafe
  contract were changed to the safe one; the B2 place-return test now uses an observed 503.
- L2 (Low), fixed: the R4 handoff named a private report path, which failed the exact-SHA
  repository scan. Private evidence is now referred to only generically.
- Open, owner decision, not changed: M4 (Medium) a provisioned identifier the coordinator
  never observed is not bound to the incident it later clears (operator reconciliation is
  the guard today); L3 (Low) `cooldown_started` is logged before its write succeeds.
- Pre-existing, not R4/R5: `sources.test.js` stale-price case uses two calendar days, so on
  a Monday the "stale" price is Friday's current session; identical since R3.
- Verification before commit: **314 unit tests**; **38 real workerd/SQLite tests** (the new
  H2 test fails on R4 code, 37 others unchanged); independent H2 reproduction fails on R4
  and passes on R5 (4/4, two status-observed controls unchanged); the R4 safe-expectation H1
  harness 4/4 and the reviewer's R4 harnesses pass except their one assertion of the old
  transport behaviour, which now fails as intended. The private Full gate runs on the
  committed head; its result and exact-SHA CI are in the private report.

Next action: fresh independent Codex review of the pushed R5 SHA (H2 pre-header loss in
real workerd, plus the R4 H1 failed-finalization and restart scenarios), then exact-SHA CI.
Do not merge, mark the draft ready, deploy or activate retrieval under this checkpoint.

---

Earlier R4 handoff (superseded by the R4 independent FAIL above):

# Handoff - PR 46 R4 durable fail-closed persistence (2026-11-05)

Snapshot: Codex on HOME-PC, branch `claude/loving-brown-48hctl`, starting checkpoint
`2ccb62bf37f60cd8b5aa9e19debb352e24b86b8b`. **R4 READY FOR INDEPENDENT RE-REVIEW.**
This handoff accompanies the focused R4 implementation commit; resolve its SHA with Git.
Implementation-team verification is complete; independent acceptance is still required.

- Durable admission markers share the budget row before fetch. Every known outcome finalizes
  atomically; failed writes return unverified busy and cannot populate cache. Restarted/lost
  outcomes quarantine access until a fresh owner identifier explicitly resolves uncertainty.
  Live known outcomes may recover durably. Timeout, abort, expiry and unexpected processing
  exits cannot silently reclaim authorization. Existing stops and consumed IDs are preserved.
- Final verification: **312 unit tests** (coordinator 63, including 23 H1 cases), **37 real
  workerd/SQLite tests** including both dry-runs, and independent H1 before/after evidence.
  Original R3 admits unsafe HTTP200 after restart; R4 returns503 with no new upstream call.
  Python reference/parity: **134 pass, 6 deselected**, loopback-only guard proven.
- Private **Full / All PASS**, including final TMP/TEMP redirection into the repository:
  tracked browser 744, private browser flows, widgets 180 PASS + 1 existing Monte Carlo XFAIL,
  real input 10 PASS + 2 Excel cases deselected. Packaging, synchronization, workbook and strict
  site build checks pass; network ledger has no problems. Workerd was run separately.
- First Full FAIL retained under `files/r4/full-gate-first/`: mobile timing and date-sensitive
  stock assertion, obsolete timeout expectation, two widget ledger JSON-read errors. Mobile
  and widget cases passed unchanged on recheck. Owner authorized the precise stock assertion
  derived from intercepted synthetic prices; ticker exclusion is retained. Subsequent Full
  runs pass; private gate source and expected artifacts were not changed.
- Private implementation report and evidence are kept outside the repository's tracked
  files; the report records publication and exact-SHA GitHub CI status.
  User-owned `.gitignore` remains byte-for-byte unchanged and must never be staged.
- M1 coordinator activation, M2 health protection, M3 production drain and Q1 response policy
  remain open. Separate CPI Excel preservation remains FAIL (canonical workbook unchanged).
  Existing Monte Carlo UX, accessibility, macOS/scaling and launcher gaps remain separate.
  Production 1.1.0 is untouched. No deployment, merge, activation, release or tag occurred.

Next action: fresh independent Codex review of the pushed R4 SHA, repeating the synthetic
SQLite stop-write failure, immediate object reset and persisted-runtime restart scenarios,
owner-ID rollback/replay and original B2/B3 tests. Check exact-SHA CI before acceptance.
Do not merge, mark the draft ready, deploy or activate retrieval under this checkpoint.

---

Historical R3 handoff follows; its readiness claims are superseded by the R3 H1 FAIL and R4
checkpoint above.

# Handoff — Yahoo Finance gateway activation and ordered source list (2026-11-04)

## Current state: B2 and B3 redone with one coordinator (R3); ready for independent re-review

Snapshot: 2026-11-04, Claude Code on HOME-PC (Windows 11), branch `claude/loving-brown-48hctl`, PR 46
(draft, not merged). **Next action: independent re-review of this branch.** Nothing was deployed.

A second independent review (Codex, of `de720dc`) returned FAIL: B1 and B4 passed, B2 and B3 failed.

| | What was wrong | Correction |
|---|---|---|
| B2 | `acquireSlot` admitted first and looked at the deadline after: a timer resuming at 20 s started a request despite the 15 s limit (HTTP 200) | The absolute deadline is checked on every wake, before admission. A late ticket is refused, never sent, and uses no budget |
| B3 | `startCooldown` compared only with its own isolate's memory, then overwrote the one shared Cache API entry: a 900 s refusal replaced a 3600 s one or a manual halt, and a new isolate contacted Yahoo at 901 s | One SQLite-backed Durable Object (`src/coordinator.js`) is now the only code that contacts Yahoo. Deadlines only move later; a halt dominates until a new `UPSTREAM_REACTIVATION_ID` |

Spacing, the in-flight limit, the budget (now any 60 s, not per minute) and coalescing moved into the
coordinator too, so they are worldwide and survive restarts. If its state cannot be verified, nothing
is sent; clients get the existing `busy` code. Why each choice: `Decisions.md`. Semantics, Workers Free
limits, what it cannot guarantee, deployment and rollback: `_services/market-data-gateway/README.md`.

**The gateway corrections take effect only when the owner deploys.** The code is 1.3.0; the live Worker
is still 1.1.0 and was not touched. **The first deployment creates a Durable Object class: `wrangler
rollback` cannot go back across it** (read "Deploy" and "Roll back" first). Workers Free compatibility
is from Cloudflare's documentation and `wrangler deploy --dry-run`; the live account has not accepted it.

### Verification (HOME-PC, Windows 11, Node 24, Python 3.13; Yahoo synthetic throughout)

The brief assumed Claude Code Cloud; this ran on HOME-PC. Linux results are in the PR's CI.

| Check | Result |
|---|---|
| `r3_reproduction.mjs` | **3 of 3 fail on `de720dc`, 3 of 3 pass now** |
| Mutation check (scratch, not in CI) | **50 of 50** deliberately broken safety properties caught by named tests |
| Randomized checker (scratch, from the independent reader) | 500 seeds x 300 steps, no invariant violated |
| `node --test _tools/tests/unit/*.test.mjs` | 289/289 |
| `gateway-runtime.test.cjs` in real workerd, including both `wrangler deploy --dry-run` | 21/21 |
| Python reference and parity tests, socket guard | 134 passed; 0 non-loopback connections |
| Desktop, CI's selection, socket guard | Rebalancer 18, Stock 57, Monte Carlo 29, CPI 117 + 2 skipped; 0 non-loopback connections |
| Browser, strict Jekyll build, resolver lock proven | pages 154, stock 74, rebalancer 132, montecarlo 40, cpi 112, freesource 143, sources 89; no failures |
| `sync_shared_py`, `build_project_zips`, `render`, `cpi_public_workbook` `--check` | all pass |

An independent read found no Critical defect and could not make the coordinator send a request it should
not. Its 5 Minor findings are fixed with regressions; its suggestions are documented, below.

Not run: the private Windows GUI gate (real mouse and keyboard; it does not replace, and is not replaced
by, any of the above). Not testable locally: Cloudflare's edge, a real client disconnect (exercised through
a service binding), output gates under slow storage, idle eviction, the live account.

### Open, for the owner

Decisions from this work:

- A redirect, 400 or 451 that names **no** wait starts no cooldown today (up to 20 a minute can reach Yahoo).
  Should it count toward the breaker? It would be a small change; left as is because it is a policy choice.
- Should the coordinator also refuse when the source is switched off? Today only the Worker checks, which
  matters only while two versions overlap. And a few seconds of per-isolate caching on `/v1/health` would
  stop anyone spending the coordinator's daily allowance through it.
- Deploying 1.3.0 is the owner's decision, as is merging.

Found by the independent review, outside this remediation and **not changed here**:

- CPI Web Scraper: the write through real Excel passed in Codex's run, but the canonical workbook-preservation
  regression failed. (An earlier local run failed with a raw COM error instead; the cause is not isolated.)
  The canonical workbook was not modified.
- Monte Carlo desktop: an unreadable output path (a folder, an exclusive lock) makes Run Simulation fail silently.
- Stock launcher: fails in a long folder path.
- Accessibility issues on both the base and this branch (axe-core: link-in-text-block, color-contrast).
- Incomplete coverage: Windows display scaling, macOS, bootstrap end to end.
- The project-wide private verification gate needs its own tracked migration.

---

The sections below describe the earlier state of this branch and remain accurate except where the table
above says otherwise.

Repository `elmatthe/elmatthe.github.io`, branch `claude/loving-brown-48hctl`, PR
<https://github.com/elmatthe/elmatthe.github.io/pull/46> (draft, **not merged**). Base:
`main` at `153c4c936c31e0cc5ff384d70628baaa068a5847`. No release or tag created; no paid
service activated; no Cloudflare DNS record, route, tunnel or custom domain created or
changed (the Worker uses its `workers.dev` address only).

## Decisions applied

- Owner authorization (stated by the owner; private, not reproduced or referenced): the
  owner's written permission from Yahoo covers display to visitors, automated retrieval
  from the chart endpoint, retrieval through a Cloudflare Worker, temporary caching and
  delivery to multiple visitors, and exchange-supplied data distributed by Yahoo.
- Activation stays explicit and fail-closed: `KEYLESS_SOURCE = "yahoo-chart"` +
  non-sensitive flag `OWNER_ATTESTATION = "owner-confirms-yahoo-permission"`, only in
  `[env.production]` of `wrangler.toml`; top-level (fresh) settings are off.
- 6B: PR opened for `7ec7c6f`, updated with verified commits. 7B: desktop parity. 9B: tests
  and CI are the qualification gates; an independent Codex review follows.

## State by checkpoint

| Checkpoint | Result |
|---|---|
| 1. Gateway | Reused `_services/market-data-gateway/`. Owner attestation; upstream spacing 1 s with a 15 s queue, 2 in flight, 20/min per isolate + 40/min per location (binding), coalescing, caches 10 min / 12 h, refusals remembered 30 min, circuit breaker (429 → 15 min, 401/403 → 30 min, 3×5xx → 2 min, shared via Cache API), `Retry-After` exposed and in the error body, optional no-Origin clients (desktop). |
| 2. Source list | `assets/js/market-data/sources.js` + `sources-ui.js`; Python `market_data/sources.py` + `sources_tk.py`; parity-tested function by function. Yahoo Finance first by default; new keys join below it; removal keeps position; last usable source stays on; capability/coverage/availability-aware sequential fallback with per-source reasons; no retry loops; legacy routing migrated. |
| 3. Rebalancer web | List editor (drag, Move up/down, arrow keys, Home/End, live announcements), Yahoo Finance panel, *Remove international examples* removed (14 holdings unchanged), exports add *Sources tried first*, *Sources skipped*, *Source order*. |
| 4. Stock web | *Market data (your source list)*; history and snapshot follow the list; latest-price-only sources never asked for history; one frequency per run; provenance in CSV/JSON/XLSX. CSV and demo modes unchanged. |
| 5. Desktop | Rebalancer 1.4.0 and Stock 0.6.0 (candidates): `Sources…` editor, Yahoo Finance through the same gateway (`gateway.py`, no browser), list persisted per app, exports/logs carry provenance. ZIPs rebuilt with the gateway address. |
| 6. Copy | "Yahoo Finance — Free Market Data" panel on both pages and in the desktop editor; no licensing or infrastructure detail in user-facing text. |
| 7. Tests | See "Verification". |
| 8. Deployment | **Deployed by the owner, 2026-11-04**: <https://market-data-gateway.elmatthe.workers.dev>, version `76998e2b-205d-4645-8f85-7a6fdf0dbad7`, Workers Free, both rate-limit bindings accepted. Verified live (below). `_data/market_data.yml` `gateway` and desktop `DEFAULT_GATEWAY_URL` now point at it (parity test keeps them equal). |
| 9. Docs | Gateway README ("Deployment status" with the live record), `PROVIDER_MATRIX.md` §10, `MARKET_DATA.md` §0/§0.1, `BROWSER_DESKTOP_PARITY.md`, `INSTRUMENT_IDENTITY.md`, `_tools/README.md`, `RELEASE_NOTES.md`, root README, desktop READMEs, guides and changelogs. |

## Live verification (2026-11-04, 02:23–02:30 UTC)

Full table and details: `_services/market-data-gateway/README.md` → "Deployment status".
Raw answers were kept in the session's scratch space only (not committed).

- **Health:** `status ok`, version 1.1.0, `keyless.enabled true`, `source yahoo-chart`,
  `activation owner_attestation`, `upstream.state ok`, limits 30/min per client, 20/min
  upstream per isolate, 1,000 ms spacing, cooldowns 900/1,800/120 s.
- **CORS and refusals (25 checks, none reaching Yahoo):** health `HEAD` 200; the site's
  preflight 204 with its origin and `Retry-After` exposed; refused as designed: methods,
  unknown path, `http://`, foreign and `null` origins, preflights (foreign origin, `POST`,
  `X-Api-Key`), missing/extra/repeated parameters (`apikey`, `shares`), URL-like and
  malformed symbols, `^GSPC`, `EURUSD=X`, `ABC.XX`, `range=10y`, `interval=1wk`. One
  observation: an empty `Origin:` header is handled like no `Origin` (desktop path), with
  no CORS headers.
- **Per-client limit:** over one connection, 30 requests answered, requests 31–40 → 429
  `rate_limited`, `Retry-After: 60`, `retryAfterSeconds: 60`, CORS headers present. It is
  per caller address (this container's rotating outbound addresses each had their own
  budget).
- **Capped smoke (7 quotes + 1 history, 6 s apart, no retries, no block):**
  AAPL 331.90 USD (NMS); VEQT.TO 60.78 CAD (TOR); YNVD.NE 42.30 CAD (NEO, Cboe Canada);
  7203.T 2,996.5 JPY (JPX, session open, ~15 min old); SAP.DE 206.65 EUR (GER);
  VOD.L 117.2 GBp → 1.172 GBP (LSE); 600519.SS 1,457.47 CNY (SHH, session open, ~15 min
  old). History VEQT.TO 1y daily: 252 rows 2025-11-03 → 2026-11-03, nothing missing,
  close and adjusted close kept apart (one distribution step on 2025-12-30). Every listing
  matched its expected exchange and currency; `src/venues.js` needed no change.
- **Not exercised live:** upstream spacing, budgets and the circuit breaker (would need
  many Yahoo requests); covered by tests against the same Worker code. Prices were not
  compared with a broker.

## Tests never reach the live gateway

- Browser suites route the configured gateway host to the in-process Worker (harness) or
  load pages with `?mdgateway=none`; `pages.test.js` (which mocks nothing else) now aborts
  gateway requests and allows exactly one `GET /v1/health` on the two market-data pages,
  and no price request on load. The opt-in `live.test.js` loads pages with
  `?mdgateway=none`.
- Stock desktop UI smoke test sets `MD_GATEWAY_URL=""` (the window checks the gateway at
  start-up; without this, the test would contact the live gateway — confirmed with a
  socket guard).
- All Python suites (`_tools/tests`, four desktop tools) were rerun under a socket guard
  that refuses any non-loopback connection: **0 blocked connections**.

## Verification (this container; every provider and Yahoo mocked)

| Check | Result |
|---|---|
| `node --test _tools/tests/unit/*.test.mjs` | 211/211 |
| `python -m pytest -q -m "not e2e"` in `_tools/tests` | 123 passed, 1 skipped (needs tkinter) |
| Desktop tool tests (Python 3.12 + Xvfb, socket guard) | Rebalancer 18, Stock 56, Monte Carlo 29, CPI 118 passed + 1 skipped (CI's Linux selection; 4 Windows-only bootstrap tests deselected, as in CI) |
| Browser suites (site rebuilt with the gateway address) | pages 151, stock 74, rebalancer 132, montecarlo 40, cpi 112, freesource 132, sources 51 — no failures |
| `sync_shared_py.py --check`, `build_project_zips.py --check`, `render.py --check`, `cpi_public_workbook.py --check`, strict Jekyll build | pass |
| GitHub CI | see PR 46 (all 6 jobs green on `eb2bb6b`; the final head is reported in the PR) |

Earlier CI fixes on this branch: stale ZIPs after a README edit (`a40cdec`); a timing race
in the CPI gateway's timeout test that also exists on `main` (`eb2bb6b`, test only,
assertions unchanged).

## Known limits

- Workers Free: 100,000 requests per day; each visit to the Rebalancer or Stock page makes
  one health request, and each uncached quote/history one more.
- The per-client limit counts per caller address; Yahoo's protection does not depend on it.
- `lastBarMayBeIncomplete` is cautious: true whenever the last date is "today" at the
  venue, even after the close.
- Desktop apps were tested on Linux with Xvfb, not on Windows or macOS hardware.

## Next action

1. **Codex:** independent re-review of PR 46 at its final head (see the PR description).
2. **Owner, after the review:** decide whether to merge PR 46, and separately whether to deploy
   gateway 1.3.0, after reading the gateway README's "Deploy" and "Roll back". Until it is merged
   the live site keeps the previous version. Optional: compare two or three of the recorded
   prices with a broker; watch Workers & Pages → market-data-gateway → Metrics.
3. **Switch off, if ever needed:** delete `OWNER_ATTESTATION` in the Worker's settings. After 1.3.0
   is deployed, `wrangler rollback` cannot return to an earlier version; see the gateway README,
   "Roll back, disable or remove".
