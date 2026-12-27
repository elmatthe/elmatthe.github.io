# Decisions

Why non-obvious choices were made, so they are not undone by accident. Append only.

## 2026-11-04: the market-data gateway's upstream coordinator (PR 46)

An independent review showed that per-isolate queues and a Cache API cooldown cannot give the
guarantees the gateway documents: an overdue request could start, and one isolate could overwrite
another's longer stop.

- **The coordinator makes the upstream request itself; it does not grant permission.** A Worker
  holding a permission can resume late and start after a stop was recorded, the same failure as an
  overdue timer. Decision, write and `fetch()` in one synchronous step inside one object leaves no
  such gap. Consequence: all Yahoo traffic leaves from the object's location, and the Worker
  isolates contain no upstream code at all.
- **Spacing, in-flight limit, budget and coalescing moved too, not just the cooldown.** Leaving them
  per isolate would have kept documented limits that are only true per isolate.
- **A sliding 60-second budget, persisted.** A fixed window allows twice the budget across the turn
  of a minute. The start times are also what spacing reads after a restart.
- **`UPSTREAM_LIMITER` removed.** The global budget is stricter than a per-location one, and a limiter
  called before admission would charge requests that are then refused.
- **`UPSTREAM_REACTIVATION_ID` is single use, remembered per value.** Comparing with the previous
  value is not enough: a rollback can restore an older value, and one set before a halt would
  authorize that halt in advance. It is deliberately not in `wrangler.toml`.
- **A coordinator failure reaches clients as `busy`, with `Retry-After: 60`.** No new error code: the
  web and desktop clients already pause on `busy`, so nothing shipped to users has to change.
- **`exports` in `wrangler.toml`, not `migrations`.** Cloudflare's current form for new Durable Object
  classes; Wrangler 4.157.0 validates it. The two are mutually exclusive, so this cannot be switched
  later. Either form blocks `wrangler rollback` across the class's creation; the rollback path is the
  attestation switch (gateway README, "Roll back").
- **Real-runtime tests use the Miniflare that Wrangler 4.157.0 bundles,** so they run the same workerd
  as the deployment. Its options are the newer `{ config, dev }` shape of a 5.x beta and may change
  when `WRANGLER_VERSION` is raised. Their temporary state is in the system temporary folder because
  workerd cannot open a SQLite path over 260 characters on Windows.

## 2026-11-05: unresolved upstream outcomes remain durable (PR 46 R4)

The R3 independent review reproduced a lost refusal: admission persisted, the SQLite outcome
write failed, then a restarted coordinator admitted another symbol. Process memory was not
sufficient, and a successful response or non-stopping refusal sometimes skipped writing.

- Admission now atomically writes its budget start and a unique unresolved marker in the
  existing state row before fetch, preserving output gates and the synchronous decision.
- Every known outcome atomically commits protective state and removes only its own marker,
  including unchanged HTTP 200/404 outcomes. SQL failure returns unverified busy without
  populating cache or incrementing the provider failure counter.
- A live instance can retry its actual observed merged outcome. After restart, outcomes
  are lost: persisted markers quarantine access indefinitely, even after storage recovers.
- Admitted cancellation, timeout and unknown abort retain uncertainty; queued cancellation
  still costs no budget. Expired leases cannot prove provider work ended. A late known
  refusal still records the provider direction. Two healthy active requests remain usable.
- Only a fresh owner identifier can clear lost-outcome quarantine, transactionally with its
  consumed history. Existing cooldown deadlines remain. Operators must reconcile and drain
  possibly running remote work; automatic expiry or state deletion is not recovery.
- Schema migration retains the same class, namespace, row and ID history. Nonempty R3 starts
  migrate conservatively to uncertainty. Malformed markers fail closed. R3 serving rollback
  is unsafe because it ignores markers; retain an R4-compatible source-off fallback instead.
- At most two markers share the existing row. Normal cost remains two row writes per start,
  approximately 57,600/day at the admission budget; migration, retries and owner IDs add cost.

Scope is H1 only. M1 source activation inside the coordinator, M2 health protection,
M3 production source-off/drain and Q1 unexpected-response policy remain separate work.
Production 1.1.0 and the separate CPI Excel preservation issue are unchanged.

## 2026-11-23: no HTTP status means no known outcome (PR 46 R5)

The independent R4 review (Codex, FAIL, finding H2 High) reproduced in real workerd that a
connection closed before response headers was finalized as ordinary unavailability: the
marker was removed and, after a restart, another isolate reached the source. The source may
have received the request and refused it; the refusal was lost with the connection.

- Only an observed HTTP status finalizes a marker. A `fetch()` rejection with no response
  retains the marker, quarantines the source and answers `busy`, like a timeout.
- The breaker counter still counts the failure; the counter and the marker are separate.
- A body lost after a status was observed finalizes that status (200 or a refusal).
  *Superseded for HTTP 200 by the R6 entry below: a status alone never finalizes a 200.*
- Cost: any transport failure now needs the owner's reconciliation and a fresh identifier,
  as a timeout already did. Workers cannot prove a failure happened before dispatch, so no
  narrower exception was attempted.

Not changed here, left for an owner decision: the review's M4 (a provisioned identifier
the coordinator never observed is not bound to the incident it later clears) and L3
(`cooldown_started` is logged before its write succeeds).

## 2026-11-23: an HTTP 200 status alone is not a completed outcome (PR 46 R6)

The independent R5 review (Codex, QUALIFIED, finding M5 Medium) showed that an observed
HTTP 200 followed by the body deadline was quarantined, while the R5 docs said a status
always finalizes. R5 also finalized a 200 whose body was interrupted without an abort.

- Owner decision: receiving HTTP 200 headers does not establish that the upstream work
  completed. A 200 whose body does not finish, whether interrupted, timed out or cancelled,
  keeps its marker and quarantines the source, exactly as a lost status does. Releasing the
  place early could defeat the protection against unresolved upstream work; availability is
  not bought by assuming it ended.
- Consequence: a genuinely incomplete response needs owner reconciliation and an explicit
  reactivation. Cached answers are still served meanwhile.
- Unchanged: a refusal status is committed when it arrives, before its body is touched; a
  complete 200 finalizes; a 200 over the 2 MiB cap is a complete answer refused by the
  gateway's own limit and finalizes. The persistence design is unchanged.
- L3: `cooldown_started` is logged only after the stop's write succeeds (derived from the
  last state confirmed on disk); a failed write logs `cooldown_not_persisted`. Stop
  calculation, precedence and storage order are unchanged.

Still open for the owner: M4 (reactivation not bound to a specific incident; an
incident-bound design is proposed privately for the next phase), M1, M2, M3 and Q1.

## 2026-11-23: a logged stop is a committed stop (PR 46 R7)

The independent R6 review (Codex, QUALIFIED) reproduced in real workerd that a SQLite
statement can return and its implicit commit still fail (a deferred foreign key): R6 had
already logged `cooldown_started` for a stop that was rolled back (L3). It also found that
an oversize body waited for its stream cancellation (L5) and that the calendar test derived
its too-old threshold from the constant it should pin (L6).

- `cooldown_started` and `source_reactivated` are logged only when `storage.sync()` confirms
  the commit (Cloudflare: it resolves only once every earlier write is on disk). Writes are
  tracked in order and confirmed in order, so a stop is logged once, in recording order,
  whatever order acknowledgements arrive in. Nothing is awaited: the admission decision, its
  write and `fetch()` stay one synchronous step, and the output gate still holds the request
  until the same commit. Considered and rejected: awaiting `sync()` in the outcome path
  before answering. It would delay every answer and protect nothing more, since the runtime
  already withholds the answer until the commit, and a reset object never resumes the await.
- A refused confirmation ends that instance: it admits nothing and writes nothing more
  until the runtime replaces it, because its memory may hold effects disk does not (a
  rolled-back reactivation would otherwise be rewritten without its consumed identifier).
  This mirrors the platform, which resets an object whose commit fails; in real workerd the
  reset happens before any handler logs, so a commit failure shows as `busy` and
  `unverified` health, never as a started stop. Statement failures keep the R6 behaviour:
  `cooldown_not_persisted`, rewrite on recovery, `cooldown_started` once that commit is
  confirmed.
- An oversize HTTP 200 cancels the rest of its body without waiting. The 2 MiB cap and the
  finalization policy are unchanged.
- The calendar test pins one session (stale) and four (too old) as literals.

Unchanged and still open: M4, M1, M2, M3, Q1, L1.

## 2026-11-23: an approval clears one incident, the one it names (PR 46 M4)

M4 (R5-R7 reviews): a never-seen `UPSTREAM_REACTIVATION_ID` cleared whatever halt or
unresolved outcome existed when the coordinator first observed it, so a value provisioned
earlier could clear an incident the owner never reviewed. Single use alone did not bind it.

- Each incident (a halt, or an unresolved outcome; never a cooldown) gets a generation and a
  128-bit nonce, stored in the singleton state row in the same write as the outcome that opens
  or changes it. Any change of scope, a further halt-level direction, a restart finding
  requests in flight, or a row written by other code (a copy of the six pre-M4 columns,
  `m4_row`, no longer matches) gives a new generation and nonce. A value written before the
  incident cannot contain its nonce. Considered and rejected: a separate incidents table with
  a unique open-incident index (more parts for the same guarantee), and a digest of the
  scope's random marker IDs (those exist from admission, before the request is an incident).
- `UPSTREAM_INCIDENT_APPROVAL = g<generation>-<nonce>` is evaluated only at the object's
  start (a secret change is a deployment, which restarts it), never by a request or a health
  read. It is accepted only for the current generation and nonce, if unused, **with the source
  switched off in that deployment** (owner decision D2), and once the incident's newest request
  is 60 s old (an instance that shut down lets a request that touches no storage finish).
  Only the first start attempt of an instance evaluates it: a request or health check that
  retries a failed start never retries the approval. A row other code changed while an
  incident was open, removing its halt or an unresolved request, keeps the source halted under
  a new incident (found by the independent review's interrupted run).
  Approval, its record and the clearing are one transaction; cooldowns are never shortened.
  `UPSTREAM_REACTIVATION_ID` is no longer read (D5).
- Owner diagnostics use Cloudflare Data Studio with the documented `SELECT` queries (owner
  decision D1): no new endpoint or token. A Data Studio query starts the object, so it also
  applies an approval while the source is off; this is the only way to start it then.
- Health (`status()`) no longer writes (D4): it does not rewrite a held outcome or reclassify
  expired leases; the data path and the object's start do. Considered and accepted: health
  can stay `unverified` until the next data request after a recovered write.
- Not done (D3 and scope): no new cooldown or provider-wait enforcement on approval; M1, M2,
  M3, Q1, L1 unchanged; L3a accepted as documented.

## 2026-11-24 — M1 coordinator activation and the M3 1.1.0 → 1.3.0 transition

- M1: the coordinator checks its own deployment's `KEYLESS_SOURCE` / `OWNER_ATTESTATION`
  (`sourceState(this.env)`) at `fetchChart` entry, before any storage is read, and again
  immediately before admission, in the same synchronous block as the fetch. A caller still on
  the previous settings (a stale isolate during a deployment) gets `source_disabled` and nothing
  is sent or written. `status()` is unchanged: production health asks the coordinator only when
  the Worker's own source is on, and data is refused regardless; changing it would have
  removed the M4 tests' way of observing a source-off start. Tests now model the owner's
  procedure (source-off deployment evaluates the approval, then the source-on deployment).
- M3: the transition uses only tracked configurations and no new subsystem. The source-off
  settings are the top-level `wrangler.toml` settings in both versions (`--env=""`), rather than
  `--var` overrides, whose values Wrangler hides. 1.1.0 is switched off with its own code
  (commit `9491eff`), so a failed 1.3.0 deployment leaves a source-off version live. The drain
  is 1,800 s, 1.1.0's longest automatic stop (its stops are isolate-local and unobservable; its
  requests last at most 23 s; it honours no longer source-named wait). 1.3.0 is deployed with
  the source off first, then switched on.
- CPI: the FRED gateway is deployed unchanged and configured; the browser tests now assert the
  configured production state (no request on load, key field enabled and empty).

## 2026-12-24 — Desktop data integrity and security (pre-UI remediation P01)

- **History window (MDD-01).** The gateway's ranges and Alpha Vantage's daily series end today,
  so the range is chosen from the start date to today at the exchange, never from the window's
  own length. The answer is then checked against the window (`history.py` `coverage_of`): more
  than 4 consecutive weekdays without a price (7 in Shanghai, Shenzhen and Tokyo), or more in
  all than one closure, a day and 8% of the weekdays, is not covered. There is no exchange
  calendar: one missing session looks like a holiday, and that is accepted. A source that
  covers less is a failed attempt and the next one is asked; if none covers the window the
  series with the most prices is used and labelled everywhere. Two sources are never joined.
  Refusing partial periods outright was rejected: a security listed inside the window is normal.
- **Offline files (SD-01, 02, 04, 05, 10).** A file is read as written or refused with file,
  line, value and reason. Dates are only `YYYY-MM-DD`: detecting day-first or month-first from a
  file's contents was rejected, because a file whose days are all 12 or less decides nothing.
  `"1,234"` is refused (1,234 or 1.234), `"1,234.56"` is read. Units are settled per row on the
  whole series, before any upper-casing; an unlabelled row beside a currency that has a minor
  unit is refused. This is stricter than the website for numbers, on purpose: the website
  should adopt the desktop's grammar, not the reverse.
- **Exports (SD-03, SEC-02).** Whether a cell can hold text is decided by the cell, not by a
  pandas dtype name, which changed in pandas 3. "Export holdings" also covers `;` and tab as
  the list separator; the other CSV exports cover the first character of a cell only.
- **Redirects (MDD-08).** A request that began with a key follows redirects only within the same
  scheme, host and port, to the end of the chain. The rule lives in a private opener, so nothing
  installed for the whole program can replace it. Headers are allow-listed (`Accept`,
  `User-Agent`): a new provider's key header is protected without being named.
- **CPI workbook (CPI-01, 04, 06).** Corrected first in `elmatthe/CPI-Webscraper` (Decisions #008
  there) and copied here from an exact revision. That repository's `main` was behind the
  website's copy, so its branch first adopts the published v0.4.0 source.
- Not changed, and recorded for later: the 7/10/35-day slack of "Data Completeness" (shared with
  the website) and gaps inside offline files; an intraday price kept as a final close after
  midnight (the website has the same defect); adjusted and plain closes mixed by two files of
  one ticker.

## 2026-12-25 — Text in the CPI workbook and in Stock's CSV files (P01-R1)

- **CPI workbook (R1-01).** A merge writes kept cells back through `Value2`, and Excel reads assigned
  text as if it were typed: stored text `=1+1` became a live formula, `2024` a number. Text is now
  written with Excel's own text mark, so it stays exactly the same text; refusing such workbooks was
  rejected, because the merge promises to keep every stored value and Excel can do so. Corrected
  first in `elmatthe/CPI-Webscraper` (Decisions #009 there), copied here from an exact revision.
- **Stock desktop CSV files (R1-02).** This replaces "the first character of a cell only" above for
  these files. The reader chooses the separator, so a text is marked wherever a cell of its own could
  start: after `,` `;` a tab or a line break, with or without quotes in between. The comma belongs to
  it because Excel's text import ends a row at a line break inside quotes. Checked in desktop Excel.
- Text after a separator **and a space** is left alone (`Down; -5% in March`): Excel keeps it as text.
  Not covered: a space, `|` or another character chosen by hand as the separator. Covering the space
  would put marks into ordinary sentences.
- The workbook export is unchanged: it has no separators. The website's CSV files and the Rebalancer's
  exports are not changed here.

## 2026-12-25 — Planning acceptance; financial correctness on the web and in the shared code (P02)

**Verdicts of the independent planning review (ChatGPT, through GitHub):** P00 accepted. P01-R1 and
P01 accepted, qualified pass. P02 approved for implementation. 13 of the 91 audit findings are
addressed and accepted and 78 were open at the start of P02; accepted progress stays at 30% until
P02 is reviewed. The wider CSV-export gaps found in P01-R1 were assigned to P02.

- **Final prices (MDW-01).** The time a source was asked decides whether a price is a close: the
  exchange's regular closing time plus two hours, from one table for both platforms. The date of
  reading was the defect. No exchange calendar and no gateway change: the gateway already states
  `retrievedAt`, and a half day only makes the rule more cautious. A copy without a usable time is
  not trusted.
- **Imported numbers (MDW-02).** The website takes over the desktop's grammar, as decided in P01. A
  decimal comma split over two cells (12 | 50) has no surplus cell, so it is recognised by its
  values; with one or two prices it cannot be told from two real columns.
- **Annualized figures (SW-04).** They are withheld when a series lacks more prices than closures
  explain. Rescaling returns by their length was rejected: it puts an assumption about the missing
  prices into volatility and Sharpe. One gap leaves them approximate, because a trading halt is not
  a broken file. Total return, drawdown, correlation, beta and regression are untouched. Limits:
  `spacing.js` / `spacing.py`.
- **Kind of price.** Adjusted closes that exist stay in use when some are missing (accepted in P01).
  Switching such a series to plain closes was rejected: it would turn a total return into a price
  return because of a hole.
- **1D, exclusions, splits (WSW-02, SW-01, SW-02).** 1D means the two latest sessions. An excluded
  security never ends a comparison. A price move alone never proves a split. What the source says
  about its closes comes first: adjusted for splits means no check, because a jump between them and
  the adjusted closes is then a payout. Otherwise the series' own adjusted closes decide, or, without
  them, the move is checked only on daily closes that are or may be as traded.
- **Month ends (CPI-02).** (Corrected in P02-R1 below: a later day is not enough.) A month is final when FRED has a value for its last expected day or a
  later one. A grace period was rejected: a fixed number of days is wrong whenever FRED is late.
  Corrected first in `elmatthe/CPI-Webscraper` (Decisions #010 and #011 there).
- **Complete or partial (CPI-03).** Decided by failed requests, not by whether a series has any value.
  An accepted answer without twelve months or more in a row of a published series is a failed part
  on the web and is named on the desktop. The desktop does not refuse it: a merge loses nothing.
- **Statistics Canada answers (WEB-01).** Only an answer that passed every check is kept; after a
  rejected one the next request also passes over the browser's HTTP cache.
- **Whole shares (RB-01).** The rules are unchanged (reduce the largest buy, then top up the holding
  furthest below its target). Their steps are taken together by searching for the size at which they
  stop, instead of a higher cap or a closed formula: a cap fails again at a wider price spread, and
  a formula would choose other shares.
- **Typed exchange rates (RB-02, RB-07).** A typed rate belongs to its pair and reporting currency.
  Storing it on the reporting currency, as the audit suggested, was rejected: it would also change
  the rate of every third currency, which nobody typed. Its inverse is not used either. Rates typed
  for another reporting currency are kept and the panel says so.
- **Holdings files (RB-04).** Over 50 holdings or misplaced values: refused, nothing changes. A
  partial import with a warning was rejected, because the message is gone when the plan is made.
- **CSV exports.** The Stock desktop rule of P01-R1 now lives in the shared desktop package and in the
  web's `toCsv`; the Rebalancer's two files and every web CSV follow it. A holdings file keeps signed
  numbers as typed. Not covered: a space, `|` or another separator chosen by hand; spreadsheet
  programs other than Excel were not tried.
- Not changed, and recorded for later: rates are still asked for in several requests, so one rate
  can combine the Bank of Canada and the ECB (now its label says so: MDW-03, MDD-04); the rest of
  MDD-09; the desktop has no split check; CPI series already received are dropped if the gateway
  becomes unreachable in the middle of a fetch (the page says so).

## 2026-12-25 — Corrections from the independent review of P02 (P02-R1)

The review ran the committed functions and found three cases P02 had left (RB-01, WSW-02, CPI-02). P02 is
implemented and waits for acceptance; accepted progress stays at 30%. The three corrections add no
finding to the 91.

- **Cash in the Rebalancer is exact (RB-01).** An allowance relative to the cash was meant for rounding and
  was real money at a large size. Rejected: a smaller or absolute allowance (it still buys shares that
  cost less than it) and a check after the plan is made (it would refuse plans that can be made). Costs
  and cash are exact decimals of the numbers shown; the bulk search of P02 is unchanged. A converted
  price keeps 2^-52, because its rate is a rounded quotient and an exact fit would be lost otherwise.
- **Largest amount 10,000,000,000,000 (RB-01).** Not a preference but what a number can hold: 15 decimal
  digits, so every cent below it and not above. It applies to the portfolio with the new money, in both modes.
- **1D needs two sessions in a row (WSW-02).** A return over a missing session is not a one-day return, so the
  security is left out. One that is a session's but not the latest, or that cannot be confirmed, is true for
  the dates it states: it is kept and marked where it is shown and exported. Leaving those out as well was
  rejected: a source is often a day late, and every closure in Tokyo or London would empty the comparison.
- **Holidays of New York and Toronto by rule (WSW-02).** Without them every holiday would look like a missing
  price. The exchanges publish the rules, so nothing is fetched or maintained. Other exchanges are
  not guessed at. This is no claim to an official calendar: unscheduled closures are not in it.
- **A later value is not the last day's (CPI-02).** Replaces the rule of P02 above: the last expected day itself
  needs a value. A US market holiday is the only explanation accepted, with the day before it present
  and a later value. Corrected first in `elmatthe/CPI-Webscraper` (Decisions #012 there). Tests that
  expected an earlier day's value for a missing last day were wrong and were changed.

## 2026-12-25 — Planning acceptance of P02; remaining functional corrections (P03)

**Verdicts of the independent planning review (ChatGPT, through GitHub, running the committed
functions):** P02 and P02-R1 accepted, qualified pass. P03 approved for implementation. 38 of the 91
audit findings are addressed and accepted, 53 were open at the start of P03 (5 MEDIUM, 48 LOW);
accepted progress is 70%. P03 has 45 of them. The other eight stay open on purpose: five go to the
redesign and three to gateway maintenance (`Open-Acceptance-Criteria.md`). P03 is implemented and
waits for acceptance.

- **A setup is healthy when its files are (DSK-01).** Importing the pinned packages missed damage in
  their dependencies and in parts that load later. Every file of every installed package is compared
  with the package's own list, and the requirements pin the whole closure. Reinstalling comes first,
  building `.venv` again second, and the old one returns if that fails. Rejected: building it again at
  every start (needs a network), and a list of hashes of our own (stale with every release).
- **Paths (DSK-02, 03).** Launchers use absolute paths, so `\\server\share` works. Limits are named
  before anything starts: cmd.exe starts no program from a folder of more than 258 characters.
  Programs started by setup write UTF-8, because pip fails on names outside the PC's code page.
- **One central bank and one day per plan (MDD-04, MDW-03).** A rate between two currencies divides two
  fixings, so both have to be of the same moment. The banks fix at different hours, and one bank can
  have today's fixing of one currency and only last Friday's of another. All currencies in use are
  asked for together and the last day with all of them is used: of the Bank of Canada, or of the ECB if
  the Bank has no such day. Two banks or two days are used only when neither has one, and it is said.
  Taking each currency's newest fixing was rejected: Monday's USD with Friday's GBP moved a GBP/USD rate
  by 0.43%. So was leaving out every currency the Bank lacks: those holdings could not be valued.
- **Fixings (MDD-05, MDW-04).** Not after today and at most 7 days old: in an answer, in a saved copy, and
  while a page or window stays open for days. It is the limit the historical rates already had.
- **Answers that cannot be read (MDD-07).** On the desktop everything that reads one source's answer runs
  inside one boundary (`errors.reading`): what goes wrong there is that source's failure, and the next
  one is asked. Checking each field where it is used was not enough: answers damaged at random still
  got past it.
- **Saved keys (MDD-03).** A file that cannot be read is reported, never replaced: it may only be
  locked. Its content is never shown. *Forget all keys* also removes the copies kept.
- **Plan limits (MDD-02)** are whole numbers from 1 to 1,000,000,000; anything else is the plan's own.
- **Failures that pass (MDW-06).** When the only source pauses, the failure says for how long and
  "Retry" is offered. "Not covered" stays final.
- **Alpha Vantage's symbol (MDW-05)** must be the one asked for when the answer names one. An answer
  that names none is used, as documented answers without it exist.
- **Ruin (MC-04, TST-06).** Binary rounding left up to 4e-13 of a withdrawal where exact arithmetic gives
  $0. A balance of a billionth of the year's withdrawal or less is $0: over 2,000 times the largest
  error found in 4,336 exact plans, and far below a cent. The engine is 2.0.1; seeded results are
  otherwise bit-identical. Rejected: computing in cents (it would change every path).
  *Superseded by the P03-R1 entry below: there is no such allowance any more.*
- **Undefined is not zero (MC-01, 02, 05).** "n/a" where nothing can be computed, "<0.01%" below the
  precision shown, 100.0% only when no path failed.
- **Consent belongs to the prices shown (RB-06):** holding, source, date, age and price. A single "yes"
  for the session was the defect; asking for each holding separately was rejected as noise.
- **Notes describe the plan shown (RB-03).** With whole shares they are worked out from the whole shares.
- **Where a horizon starts (SW-05).** The last close on or before its first day; 31 December for YTD.
  That is how published one-year and year-to-date returns are measured. Making YTD start like the others
  used to, with the first close after the start, was rejected: the year's first session would be missing.
  Totals change by one session's return. The desktop keeps the dates the user enters.
- **Short samples (SW-05)** are less than six calendar months, not 182 days: half a year has 181 to 184.
- **Completed weeks and months (SD-06)** are complete in the data as well as on the calendar. The rule
  looks at when the next price is due, so files of monthly prices dated on the first of the month
  keep their last one. The desktop has no holiday list: a month that ends on a closure is kept when the
  file goes on or the closure is short, and left out with a note otherwise.
- **No variance (SW-07)** is one limit, 1e-9, for Sharpe ratio, correlation and beta, on both platforms.
- **The sample file (SD-11)** stays three days long; its instructions name the Daily frequency. A longer
  sample would need invented or licensed prices.
- **CPI repository, root `config.toml`.** `scripts/verify.py` there fails one gate on purpose: the file is
  tracked, although it is meant to hold a private key. It equals the blank template and no revision ever
  held a key. Untracking it changes a file of the owner's working copy, so that is the owner's decision.
- Not changed, and recorded: half cents print differently on web and desktop (display only); a folder
  literally named `%VAR%` cannot be started by cmd.exe.

## 2026-12-26 — Corrections from the independent review of P03 (P03-R1)

The review ran the committed functions and found two cases P03 had left: P03-R1-01, of MC-04 and TST-06, and
P03-R1-02, of MDW-03. P03 and P03-R1 are implemented and wait for acceptance; accepted progress stays at
70%, 38 of 91. The two corrections add no finding to the 91.

- **$0 is decided exactly, without an allowance (P03-R1-01).** An allowance relative to the withdrawal was
  meant for rounding and was real money at a large size, as in RB-01 before it: $500 left after a
  withdrawal of a trillion was ruin. It was no limit for rounding either, which every later year
  multiplies. Each path now carries the most by which rounding can have moved its balance; a balance
  within that is worked out again in exact decimals, and only then. Method, limits and what a number can
  hold: `CALCULATION_METHODOLOGY.md`, section 3.
  - Rejected: a smaller share or a fixed amount (wrong in the same two ways); calculating in decimals
    throughout (every seeded result would change in its last digits, and it is much slower); refusing
    large amounts (they can be decided).
  - Numbers stand for the decimals they are shown as, the rule of RB-01. An input with more digits than a
    number holds is kept as typed, because the number alone cannot tell a cent at 10^15.
  - Only wrong outcomes change: 400 seeded runs with 119,250 paths are bit-identical to P03. The engine stays
    2.0.1, which was never released.
  - Cost: none that can be noticed for ordinary plans. A path is worked out exactly once at most. The
    slowest plans that could be made up (10,000 paths over 240 years, all decided exactly) take 8 seconds
    on the page and under 20 on the desktop.
- **The name of the saved latest rates carries the version of their rule (P03-R1-02).** Rates saved by an
  earlier version were taken for fresh after an update and brought back two days in one plan. The new
  version saves them under `latest.v2` and removes the old ones when a page loads.
  - Rejected: converting old copies that happen to hold one day (it saves one request and trusts the rule
    that was wrong), and clearing the browser's storage (histories, keys, prices and settings are fine).
  - Accepted: when no bank answers on the first visit after the update, there are no rates until one does or
    the user types them. The old copy would be a guess at which day it holds.
- **The desktop needs no such step (P03-R1-02).** Neither the released nor the current code writes an exchange
  rate to disk or keeps one between two starts (both were run to check it).
- Not changed, and recorded: the Date column of Stock's workbook is too narrow at Excel's default width and
  shows ########; the half cents and the `%VAR%` folder are named under P03.

## 2026-12-26 — Planning acceptance of P03 and P03-R1; release candidate (P04-A)

P03 and P03-R1 are accepted (qualified pass). Accepted progress is 85%: 83 of the 91 audit findings (HIGH 3 of
3, MEDIUM 19 of 22, LOW 61 of 66), eight deferred. Planning approved the exact decision at $0, the start of the
Stock horizons and the common fixing day of official rates; they are not reopened without a new, concrete defect.
P04-A prepares the publication and does not carry it out: `Release-Candidate.md`. P04 is not accepted.

- **CPI: the template is tracked, the local configuration is not.** `config.example.toml` was added and `config.toml`
  is no longer tracked, first in `elmatthe/CPI-Webscraper` (Decisions #014 there, with what was rejected). The
  program, its default file and the download are unchanged. The history was not rewritten: the tracked file was
  always blank. `scripts/verify.py` there now also looks at what is staged (a key that was added and then blanked only
  in the file passed it), and its tests run in a new clone.
- **No download was rebuilt.** The tests and documents that changed are not in the ZIPs, and planning has already
  verified these four files. A rebuilt file would have to be verified again.
- **CPI is merged first, the website second.** The copy here names its source, so the source has to be there. Either
  can be taken back alone: the website does not depend on the CPI repository.
- **A way back for CPI leaves `config.toml` untracked.** A plain revert would track it again, and the next pull would
  overwrite a saved key without asking. Tried: it does.
- **The candidate pages are shown from the owner's own PC,** not from a preview address on the Internet.
  Yahoo Finance and FRED cannot be tried there, because both gateways answer browsers from the real site only. They
  were not opened for it: that would be a deployment.
- **The release labels and dates change after publication, in a change of their own.** What was verified is what is
  published, to the byte. Until then the pages say "Updated Nov 3" or "Nov 4, 2026", and the programs keep their version
  numbers.
- **Merging into `main` is publishing, so every check comes before it.** An independent review (Codex, public files only)
  saw that the first draft compared the result only afterwards. The merge that GitHub prepares for a pull request is
  compared first now. A separate approval of the deployment would need another way of hosting or a workflow; that was
  not proposed. The same review found commands that would not have stopped at a mistake, a way back that failed after
  the closeout, and steps of the checklist that gave another result than stated. The commands are now run from the
  document itself against throwaway repositories, with the mistakes put in (a moved `main`, a failing job, a late push,
  a wrong download).
- **Seen in P03 and classified now.** The narrow Date column of Stock's workbook: a later UI improvement, the dates are
  right. Half cents and the `%VAR%` folder: documented limits. None stops the release; the published version does the
  same.
- **New, from the scaling check:** at 125% and 150% some desktop controls are outside their window or dialog, in the
  published versions too. Not corrected (it is layout, and the redesign follows); a criterion is proposed in
  `Release-Candidate.md`, section 6, for planning to accept.
- **Pillow 12.2.0 in the Stock program was not raised now.** Its security notices are about hostile image files, and the
  program opens only the charts that it has just drawn. Raising it would mean a new ZIP to verify, for no gain a user
  would have. It belongs to the next rebuild; planning may decide otherwise.
- **macOS was not tried**, because no session on the Mac could be reached. A Mac of GitHub's CI was considered and left
  to planning: it needs a change of the workflow, and it cannot show what a person sees at the first start.

## 2026-12-26 — Planning acceptance of P04-A; security update and final candidate (P04-B)

P04-A is accepted (qualified pass). Planning checked itself: the heads and their ancestry, the six commits and their
files, CI of `64a14a6`, the identities of the four ZIPs, the copies (29 of 30 CPI files, 18 shared files), and the CPI
configuration. It did not repeat the runs on Windows, in Excel and in the browser; those stay "reported by the agent".
Accepted progress stays at 85%, 83 of 91 findings, eight deferred. P04-B is executing, P04-C is pending.

- **The Stock program gets Pillow 13.0.0 now.** Planning reversed P04-A here: a version that is known to be vulnerable is not
  handed out when a corrected one exists, even if the program opens only its own charts. Only that package and only
  that ZIP. Figures, charts and exports were compared with the old version and are the same.
- **A test keeps the programs on one version of a package.** Monte Carlo already had 13.0.0, and nothing noticed the
  difference. CPI is left out: its requirements belong to its own repository.
- **The Mac check is a workflow of its own, started by hand.** Planning keeps the seven jobs of `ci.yml` as the condition for a
  merge. It works the programs from inside (`native_drive/`), because nobody can click there, answers their file dialogs
  itself and refuses every outside connection. It does not replace the owner's check on a Mac.
- **Two launcher tests used a real path of another system.** Python 3.11 refuses that, pytest crashed, and the setup and
  repair tests behind them did not run. It showed only on the Mac, because CI and HOME-PC use newer versions. The
  launchers were right.
- **The checks before a merge are functions in `Release-Candidate.md`, the same for every merge.** The seven jobs are found by
  commit and event now, and must have tested that commit on that `main`; before, green ticks were counted, whatever they
  belonged to. The files are compared before the merge and again after it: GitHub refuses a moved branch, but not a moved
  `main`.
- **An exclusive window instead of a rule on GitHub.** Neither `main` is protected, and planning does not want that changed
  now. So for that time nobody and nothing else may touch the two repositories, and each merge looks once more itself.
- **The closeout goes through the same checks,** because its merge publishes too. Only documents and the dates may change.
- **An empty answer is no proof.** In the first version of the closeout checks Git did not understand one pattern, printed nothing,
  and "nothing" passed as "nothing else changed". The rehearsal found it. Such a comparison now needs its command to
  succeed first.
- **Smart App Control.** The checklist said "More info, Run anyway". With Smart App Control on there is no such button:
  Windows 11 refuses every downloaded `.bat`, as tried with a harmless one. The checklist now says what each message means,
  and that no protection is switched off. What the pages should say, or whether the programs should be signed, is open
  (`Release-Candidate.md`, section 6).
- **Approved for later by planning:** the scaling criterion, for the desktop programs and not as part of the website's redesign;
  the "Updated" dates, in the closeout, with the real day of publication.
- **Codex reviewed the new procedure once, as planned** (public files only): "yes, after corrections". Its eight points were tried
  and corrected. An empty answer or a failed command could count as `OK`. A third parent of a merge, the jobs of another
  pull request and a step that was left out were not noticed. A new page could slip into the closeout. The way back left
  the closeout in when something else had reached `main`. `verify.py` found no key in a new clone. The advice for a key that
  is only staged was missing. The Mac check unpacked a ZIP that it had just called wrong. The corrected text has not been
  reviewed again; each of its examples is a case of the rehearsal now.
- **`verify.py` of the CPI repository knows a FRED key by its form** (`f75ed41` there, Decisions #014). It compared with the key
  saved beside it, and a new clone, in which a release is checked, has none. This moves the accepted CPI revision by one
  commit; the program and its download are the same.

## 2026-12-26 — The agent does the owner's acceptance tests; Smart App Control on the pages (P04-B-VERIFY)

The owner has handed every manual test of `Release-Candidate.md`, section 5, to the agent, and has passed on that planning
accepted the revisions of P04-B (website `838fbda`, CPI `f75ed41`). Accepted progress stays at 85%, 83 of 91 findings, eight
deferred. The full text of this assignment did not reach the agent; it worked from the points in the owner's message. Its own
choices, for planning to confirm: the words of the notes and of two criteria, the corrected half sentence in the CPI guide, the
new step on the Macs, and the longer wait in two gateway tests.

- **A result says who stood in for a person or a service.** "Passed, service simulated" is not "passed live", and no result
  claims that a person looked. The steps lost their boxes: nobody is meant to tick them any more.
- **Microsoft Defender's verdict stops the publication.** Downloaded in Edge or Chrome, three of the four new ZIPs are removed as
  a trojan; today's published ones are not. Everything points to a false alarm. That is for Microsoft to say, not for the agent.
- **The files are not changed to make the verdict go away.** Trying variants until a scanner is silent shows nothing about a
  file. The way is Microsoft's own check of the files as they are.
- **A download in a real browser belongs to every release check from now on.** Git, curl and Python fetch a file without the
  mark of a download, and neither Defender's cloud nor Smart App Control looks at such a file. That is why all the checks
  before were blind to both.
- **The pages say "leave it on"** and point to the web app. They do not say that a file without the mark starts: that would tell
  visitors how to get round their own protection.
- **One text for all four guides** (`_includes/smart-app-control.html`), before the download steps; one line beside each download.
- **A second agent read the notes and the new Mac step** without knowing the reasons behind them, before the last commit. Nine
  points, all corrected. Two had passed every check of the author: a link that ended under the bar at the top of the page, and a
  step that passed although Safari had downloaded nothing. A check that its author also wrote shares the author's blind spots.
- **A gateway test that failed once in CI was not simply repeated.** Nothing about the gateway had changed. The test took a request
  to be out after 400 ms; here it usually takes 50 ms, but on a crowded core one of six took 2.3 s. The two tests with that
  assumption wait 3 s now. Publishing needs seven green jobs in an exclusive window; a test that fails by chance has no place there.
- **The CPI guide's half sentence about a gateway "once it is set up" is gone.** The gateway has been running since 2026-11-24, and
  the note beside it sends people to the web app for exactly those columns.
- **The READMEs inside the ZIPs stay as they are.** Correcting them would make four new files. It is a criterion for the next
  version of the programs.
- **Signing is no way out for the present starters.** P04-B named it as an alternative. Windows knows no signature for a
  `.bat`, so it would take another kind of starter.
- **The check on GitHub's Macs opens a copy that Safari has downloaded, and stops where macOS offers "Open Anyway".** Going on takes a
  person's password. Switching Gatekeeper off there would try another Mac than a visitor has.
