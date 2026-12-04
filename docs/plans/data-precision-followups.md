# Plan: data precision follow-ups

**Status**: The owner accepted the recommendations in chat on
4 December 2026 and asked for them to be built. One-year beta only.
A missing short-term investment and a missing stock-based pay figure
count as zero. Free cash flow after stock pay and net share issuance
are reported beside the composite; they do not replace `fcfYield`.
The five-split check is recorded in `docs/research/data-sources.md`.
The rule held on NVDA, CMG, AVGO, AMZN, and GSAT.
**Zone**: red for `contracts/methodology.json` and any route in
`backend/infrastructure`. Yellow for the engine modules and the admin
pages. Green for the memos and `contracts/roadmap.json`.

## Goal

Finish the data precision work that still changes a decision:

1. Confirm the split rule the live market cap already depends on.
2. Put beta and the earnings-release flag in front of the committee.
3. Land the three factor changes the owner accepted on 4 December 2026.

The list came from comparing this repository with the Python client
of FinancialData.Net (<https://github.com/financialdatanet/fdnpy>) on
16 November 2026. We take ideas from its field list and transport. We
do not take its code or its data.

## Where each item stands

| Item | What | State on `main` | Decision |
| --- | --- | --- | --- |
| `DP-01` | Split-adjusted share count | Built: `share_count.split_factor`, `shares_as_of`, used by `screen.py`, `universe_screen.py`, `backtest_inputs.py` | Checked on 4 Dec 2026. The rule held |
| `DP-02` | Fallback share count | Built: `weightedDilutedShares` in `contracts/fundamentals.json` `shareFlows`, read by `share_count.py` | Checked with DP-01. GSAT used this fallback |
| `DP-03` | Retry a dropped connection | Built: `http_client.HttpTransportError` after four attempts | Done |
| `DP-04` | Compressed responses | Not built | Dropped. The backfills are finished; daily volume is small |
| `DP-05` | Provider error text | Built: `_status_text` keeps the JSON `message`, cut to 160 characters, never the raw body | Done |
| `DP-06` | Security identifier on corporate actions | Not built. `test_alpaca_data.py` asserts `cusip` is absent | Optional (step 6) |
| `DP-07` | Connection reuse | Not built | Dropped. Rate limits set the pace |
| `DP-08` | Short-term investments in net debt | Tag stored. No formula uses it | Built. A missing tag counts as zero |
| `DP-09` | Free cash flow after stock compensation | Tag stored. No formula uses it | Built beside `fcfYield`, group reported. A missing tag counts as zero |
| `DP-10` | Net share issuance | Not built | Built, group reported. Not in the composite |
| `DP-11` | Beta against SPY | Not built | Built, one year, group reported |
| `DP-12` | Earnings release from 8-K item 2.02 | Not built. Fact sheet `E` rows carry form and date only | Built. Item 2.02 reads `8-K, results` |
| `DP-13` | Insider trades and short interest | Not built | Deferred until after the M12 decision |
| `DP-14` | Field selection on the screen route | Not built | Deferred. No caller needs it |

## Non-goals

- No paid data source and no new dependency. The Lambda stays on the
  standard library.
- No factor enters the composite without the owner's answer in chat.
  The owner gave that answer on 4 December 2026. Enterprise value,
  invested capital, and net debt now subtract short-term investments,
  so earnings yield and free-cash-flow yield change for a company
  that reports them.
- No broker, order, limit, leverage, kill-switch, breaker, or hold
  file changes. Those are red and not needed here.
- No insider names, no forecast earnings dates, no compression, no
  connection pool.

## Timing

The monthly rebalance runs on the first Saturday at 18:00 Hong Kong
time (`MonthlyRebalanceSchedule`). The owner asked for the accepted
formulas on 4 December 2026, so this change includes them. Reported
factors do not enter the composite. Earnings yield and free-cash-flow
yield divide by enterprise value, so both move when a company reports
short-term investments. That changes value scores and the screen after
a deploy. The Saturday 5 December 2026 run keeps the previous scores
until then. The go-live gate compares a scoring hash, so the November
2026 backtest is not measurable against version 8 until the backtest
job is rerun. Notes and reported factors do not change that hash.

## Order of work

The owner accepted the recommended answers and asked for the work in
one change. The steps below are the record of what was built. A later
change starts from `main`, follows
`.cursor/skills/verify-change/SKILL.md`, and fills in the pull
request template.

### Step 0: Roadmap rows (green)

Add the remaining items to `contracts/roadmap.json` so the dashboard
shows them. One milestone, `DP`, title `Data precision follow-ups`,
plan `docs/plans/data-precision-followups.md`, zone `yellow`,
`dependsOn` `["M06"]`, status `done`. The steps that were built:

| Id | Title | Status |
| --- | --- | --- |
| `DP-T01` | Confirm the split rule on real splits | done |
| `DP-T02` | Beta against SPY on the fact sheet | done |
| `DP-T03` | Earnings release flag from 8-K items | done |
| `DP-T04` | Factor proposals the owner accepted | done |
| `DP-T05` | Land the accepted factor changes | done |

`DP-T06`, a security identifier on corporate actions, was not
recommended and was not built. The sections below are the original
brief.

Then `python3 scripts/sync-contracts.py`,
`python3 scripts/check-contracts.py`, and the admin `npm test`
(`roadmapModel.test.ts` reads the shape). If the roadmap schema or
its tests reject a non-`M` id, use `M13` with the same title and say
so in the pull request.

### Step 1: Confirm the split rule (`DP-01`, `DP-02`)

Why: market cap already depends on an unconfirmed rule.
`share_count.py` treats a cover-page count
(`dei:EntityCommonStockSharesOutstanding`) as a count on its stated
`end`, and a balance-sheet count or a weighted average as already
restated for any split before `filed`. If that is wrong, every
company with a recent split has the wrong market cap, and so the
wrong `earningsYield` and `fcfYield`.

Work:

1. From `corporate-actions/splits.jsonl.gz` in the data bucket, pick
   five forward and reverse splits since 2022 for universe members.
   Prefer one 10-for-1 or larger, one reverse split, and one company
   whose next filing came within 60 days of the ex-date.
2. For each, read the company-facts JSON (`sec_edgar.company_facts`)
   and write down: the cover count and its `end`, the balance-sheet
   count and its `filed`, the weighted diluted count and its `filed`,
   the split ex-date and ratio, and the market cap `shares_as_of`
   produces the day before and the day after the ex-date.
3. The rule holds when the market cap moves by the price change only,
   not by the split ratio, on both sides of the ex-date.
4. Write the table into `docs/research/data-sources.md` under a new
   heading `Split rule check`. Use real tickers; they are public
   companies, not people.
5. If one case breaks the rule, stop. Write the case in the memo,
   add a failing test in `test_share_count.py` that reproduces it
   with invented values, and ask the owner before changing
   `share_count.py`. A fix changes live scores.

This step reads AWS data. Use the read-only credentials the
deploy role allows, or ask the owner to run a short script the agent
writes. Do not write to the bucket.

Evidence: the memo table, and the test run.

### Step 2: Beta against SPY (`DP-11`, yellow then red)

Why: the committee sees volatility but not market sensitivity. Beta
helps the chair judge how a name moves with the market and helps the
owner read the portfolio's risk.

Owner choice before the red write: one-year beta only (recommended),
or also three-year.

Work:

1. Tests first in `test_factors_trend.py`: a series equal to SPY
   gives 1; a series of twice SPY's log returns gives 2; a flat
   series gives 0; fewer than 252 aligned returns gives `None`; a
   missing close on one side drops that day from both.
2. `factors_trend.beta_252(snapshot, params)`: covariance over
   variance of daily log returns of adjusted closes, aligned on the
   market calendar like `volatility_252`. `snapshot` needs SPY's
   adjusted closes; pass them in through `snapshot.build` as a
   `benchmark` argument rather than reading storage in the factor.
   Find where SPY bars are already loaded (`alpaca_bars.py`,
   `backtest_inputs.py`) and reuse that loader.
3. Red: add `beta252` to `contracts/methodology.json` beside
   `volatility252`, in group `reported` (the group the composite
   does not weight, as for `volatility252`), with a formula,
   `status` `provisional` until the owner accepts it, and a citation
   from the knowledge base. Ask before this write. Run the contract
   sync and check scripts.
4. Add a row to `factor_golden.json` for the five golden companies.
   `test_factor_golden.py` must pass.
5. The fact sheet shows it through `_factors` with no new code if it
   lists every register factor; otherwise add one `F` row, label
   `Beta (1y)`, formatted to two decimals.
6. Admin: the Screen page column list, if it enumerates factors.

Evidence: engine unit tests, `mypy`, `ruff`, the contract check, and
one fact sheet printed for a fixture company.

### Step 3: Earnings release flag (`DP-12`, yellow)

Why: the committee and the brief show "8-K" for every current report.
A results release (item 2.02) is the event that moves a price and
should be called out.

Work:

1. Measure first. Count the 8-K rows a normal day keeps for the
   universe (from `ingest_jobs._filings`). If the count is under 100
   a day, look up every row; otherwise holdings and the latest
   shortlist only. Record the number in the pull request.
2. Tests first in `test_ingest_jobs.py` (or a new
   `test_filing_items.py`): an 8-K whose submissions row has
   `items` `2.02,9.01` is stored with `items: ["2.02", "9.01"]`; a
   10-Q is not looked up; a lookup failure stores no `items` and the
   day still succeeds.
3. `sec_edgar.submissions(cik)` already exists. Read
   `filings.recent.accessionNumber` and `filings.recent.items`, match
   on accession, and keep `items` only. Never store address, phone,
   or tax number fields. One submissions call per CIK per day, kept
   under the 5-a-second SEC cap by the existing limiter.
4. `fact_sheet._filings` labels a row `8-K, results` when `items`
   contains `2.02`. The brief's watch list uses the same label.
5. Old rows have no `items`. They keep the plain label.

Evidence: engine tests, and the measured count.

### Step 4: Factor proposals and backtest (`DP-08`, `DP-09`, `DP-10`)

The owner accepted the recommended formulas on 4 December 2026
without the four-way backtest. The text below is the comparison that
was not run. The go-live gate stays not measurable until that job is
rerun on version 8.

Why: these change which companies rank highest. They are only worth
it if the backtest says so, and only the owner can accept them.

Ask the owner these in chat first, with the agent's recommendation:

| Question | Recommended answer |
| --- | --- |
| `DP-08`: a missing `shortTermInvestments` counts as zero, as a written exception in the register? | Yes. Most companies without the tag hold none; `None` would drop them from three factors |
| `DP-09`: replace free cash flow in `fcfMargin` and `fcfYield`, or add `fcfYieldAfterStockPay` beside it? | Add beside it first, compare, then replace if it wins |
| `DP-09`: a missing `shareBasedCompensation` counts as zero? | Yes, same reason |
| `DP-10`: add `netShareIssuance12m` (direction lower, group quality)? | Yes, as a candidate in the comparison only |

Work, after the answers:

1. Coverage. From the latest fundamentals coverage report, record how
   many universe companies report `shortTermInvestments` and
   `shareBasedCompensation`. Put both numbers in
   `docs/research/methodology-provisional.md` with one row per
   proposal.
2. Tests first: hand values in `test_factors_value.py` and
   `test_factors_quality.py` for a company with and without each tag;
   `netShareIssuance12m` uses split-adjusted counts from
   `share_count.shares_as_of`, so a 2-for-1 split alone gives 0.
3. Implement behind a register variant, not by editing the live
   formulas. The backtest job reads the register; give it an optional
   `variant` input (yellow, `jobs_handler.py` and `backtest.py`) that
   loads `contracts/methodology-variants/<name>.json` overlays. If the
   backtest cannot take an overlay without a red change to
   `contracts/methodology.json`, ask before the write.
4. Run the `backtest` job four times with `portfolioSize` 20: the
   current register, `+DP-08`, `+DP-08 +DP-09`, and
   `+DP-08 +DP-09 +DP-10`. Use the same months as
   `docs/research/backtest-2017-2026.md` (early through 2021-12,
   holdout from 2022-01).
5. Write `docs/research/data-precision-backtest.md` from
   `docs/research/_template.md`: one table with annual return,
   volatility, maximum drawdown, Sharpe, turnover, and hit rate
   against SPY for each run, split early and holdout. List the names
   that enter and leave the current 20 under each variant.
6. Show the table to the owner. Stop until the owner says which
   variants to keep.

A variant is worth keeping only if the holdout is no worse on
drawdown and better on return or Sharpe, and turnover rises by less
than a third. Say so in the memo; the owner decides.

### Step 5: Land the accepted changes (red)

1. Ask before writing `contracts/methodology.json`. Move each
   accepted overlay into the register, bump its version, and remove
   the overlay file.
2. Update `factor_golden.json` in the same pull request.
3. Run the `screen` job by hand after deploy and compare the
   shortlist with the last stored one. Put the entering and leaving
   names in the pull request.
4. Merge and deploy at least two days before the next first-Saturday
   rebalance.

Rollback: revert the register change and redeploy. The next screen
uses the old formulas. Thesis rows written under the new scores stay.

### Step 6: Security identifier (`DP-06`, optional, yellow)

Why: audit trail for reused tickers only. No join uses it.

1. Change the `test_alpaca_data.py` assertion that `cusip` is absent.
   Fixtures carry invented values.
2. `alpaca_data._action` keeps `cusip`, `oldCusip`, `newCusip`, or
   `None`.
3. They stay in the private bucket. Not on the dashboard or the
   public API.

## Files

```
contracts/roadmap.json                       (step 0, green)
docs/research/data-sources.md                (step 1)
backend/lambda/engine/share_count.py         (step 1, only if the rule fails, after asking)
backend/lambda/engine/factors_trend.py       (step 2)
backend/lambda/engine/snapshot.py            (step 2)
backend/lambda/engine/fact_sheet.py          (steps 2, 3)
backend/lambda/engine/ingest_jobs.py         (step 3)
backend/lambda/engine/sec_edgar.py           (step 3, read only if possible)
backend/lambda/engine/brief.py               (step 3, label only)
backend/lambda/engine/factors_value.py       (step 4)
backend/lambda/engine/factors_quality.py     (step 4)
backend/lambda/engine/backtest.py            (step 4, variant input)
backend/lambda/engine/jobs_handler.py        (step 4, variant input)
backend/lambda/engine/alpaca_data.py         (step 6)
backend/lambda/engine/test_fixtures/factor_golden.json
contracts/methodology.json                   (steps 2, 5; red)
docs/research/methodology-provisional.md     (step 4)
docs/research/data-precision-backtest.md     (step 4, new)
```

## Invariants this change preserves

- Nothing uses a number before its `filed` date.
- A missing input gives `None`, except where the owner writes a
  zero exception into the register (step 4).
- Raw and adjusted prices stay in separate files.
- Headers and secret values stay out of the log and out of error
  text.
- Thresholds live in the register. No threshold literal in a factor.
- `IngestEnabled` off means no outbound request.
- A second run of a job writes the same files.
- The owner accepted the composite-input change on 4 December 2026.
  Reported factors stay out of the score.

## Done when

- Engine unit tests pass:
  `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`.
- `python3 -m mypy --ignore-missing-imports backend/lambda/engine`,
  `python3 -m ruff check backend/lambda scripts .cursor/hooks`, and
  `python3 scripts/check-contracts.py` are clean.
- Admin `npm run lint`, `npm test`, and `npm run build` pass when a
  page or the roadmap changed.
- The split-rule table is in the data-sources memo.
- A fact sheet shows `Beta (1y)` and an `8-K, results` row.
- Roadmap steps `DP-T01` to `DP-T05` are done. `DP-T06` was not built.
- The four-way backtest was not run. The gate's backtest criterion
  stays not measurable until the job is rerun on the version 8
  scoring hash.

## Open questions

Answered on 4 December 2026: the split rule was checked in this
environment, beta is one year, and the four factor questions took the
recommended answers. `DP-13` and `DP-14` stay deferred until after
the M12 decision.
