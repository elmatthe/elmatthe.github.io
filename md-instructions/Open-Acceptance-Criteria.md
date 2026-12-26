# Open findings carried forward, as acceptance criteria

The pre-UI audit found these; they were reproduced and deliberately left as they are (planning decision of
2026-12-25). None is fixed. The redesign, or the next maintenance of the gateways, is complete only when the
criteria of its part pass. Write the test first: it must fail on today's code.

## UI/UX redesign

| Finding | Today | Criterion |
|---|---|---|
| **WEB-02** (MEDIUM) menu at phone width | Below 600 px the menu opens with a pointer only: its label cannot be focused, has no name, and the links stay hidden (minima's `header.html` and `_layout.scss`). | At 390 x 844, Tab from the top reaches the menu control, which has a name and `aria-expanded`; Enter and Space open it; the next Tabs reach Projects, Software and About; Escape closes it and returns the focus. At 1440 px nothing is lost. |
| **WRB-02** (MEDIUM) overlapping price runs | *Get prices* stays enabled while prices are loading. Repeated clicks send duplicate requests, reach the visitor's limit, and late failures erase prices already verified on screen. | With the 14 sample holdings and three quick clicks: the button (and each row's) is disabled or ignores the repeat, the gateway gets exactly 14 quote requests, 14 rows are still verified ten seconds later, and the status ends with "all 14 priced". A failure never replaces a price obtained after its request started. |
| **WRB-04** (MEDIUM) blank rows and blank shares | An untouched row, or a target with blank shares beside the placeholder 0, withholds the whole plan and advises to get prices. | Two priced holdings and one untouched row give a plan. A holding with a 20% target and blank shares either gets a plan with 0 shares or is marked on its Shares field. The reason shown is the actual one, with a name for the row. |
| **WRB-07** (LOW) number formats | `1,000`, `$3000` and `3 000` are answered with "greater than 0", in the budget and in a price file. | A number in a format that is not accepted is said to be that, with the accepted form; the budget field has `aria-invalid`. Zero and negative amounts keep "greater than 0". What is accepted does not change: it is the same on web and desktop. |
| **WRB-08** (LOW) price files | `gbx` is refused where `GBX` and `GBp` are read; a column named `Date` is ignored where `date` is used. | A file with `gbx` and `Date` prices VOD.L at 1/100 and shows "(dated ...)" on the row, in the plan and in the exports. `GBP` stays pounds. |
| **Stock, "Price files" field** (seen in P02-R1, not one of the 91) | On a 360 px phone with fonts wider than Windows' the file field is wider than the page, which then scrolls sideways (5 px with Arial). | At 320, 360 and 390 px, with Arial and DejaVu Sans, `document.documentElement.scrollWidth` is not greater than `clientWidth` on the Stock page, with and without chosen files. |

## Desktop programs

Seen in P04-A, accepted by planning on 2026-12-26; not one of the 91 findings. It belongs to the desktop programs and is
not part of the website's redesign by itself. It asks for controls that can be reached, not for new windows.

| Finding | Today | Criterion |
|---|---|---|
| **Display scaling** (LOW) | At 150%, *Fetch & Analyze* and *Export* of Stock and some buttons of the Rebalancer and Monte Carlo are outside the window until it is maximised. In the Rebalancer's API-keys dialog, *Forget all keys* cannot be reached at 125%, nor the Alpaca fields at 150%. | At 1920 x 1080, under 100%, 125% and 150% Windows scaling, every required control in each window or dialog must be reachable. Dialogs that cannot fit must support appropriate resizing or scrolling. |

## Gateway maintenance

These need a new deployment, which only the owner makes. The production gateways are unchanged.

| Finding | Today | Criterion |
|---|---|---|
| **GW-01** (LOW) CPI gateway hides `Retry-After` | The header is not listed in `Access-Control-Expose-Headers`, so the page cannot read it and sends up to three times the requests while FRED limits the visitor's key. No wrong data. | Every refusal that carries `Retry-After` also exposes it; a client that sees only exposed headers sends 13 requests for 13 series after a 429 with `Retry-After: 30`, and none again. |
| **GW-02** (LOW) CPI gateway accepts lists as dates | `["2024-01-01"]` passes the date check: an uncaught error for a monthly series, an answer of the wrong shape for a daily one. Only a hand-made request can do this. | `["2024-01-01"]`, `[["2024-01-01"]]`, `20240101`, `{}` and `true`, as start and as end, for a monthly and a daily series: HTTP 400 `invalid_dates`, no request to FRED. A list as a date in FRED's answer is `upstream_invalid`. |
| **GWC-02** (LOW) a very long `Retry-After` | From 65 digits on it is ignored; 64 digits stop the source, as intended. | 200 nines are an unlimited wait: a 503 that carries them stops the source until the owner approves. |
