# Plan: Correct the committee close-out

**Status**: Done
**Zone**: yellow

## Goal

The close-out of M08-T12 overstated what the live run did, and the
dashboard still shows that run as unfinished. This change corrects the
record and the four engine and page bugs found in the review.

A chair buy is still refused only when both year-on-year facts are
present and both are a negative percent. The live chair for DXC bought
once, then held. That hold is the stored decision. A second buy is
still stored as avoid when the name is not held, and as hold when it
is held. The evaluation passes when DXC is not a buy.

## Non-goals

- No new monthly rebalance and no new committee evaluation.
- No change to the decline rule, the kill-criterion ranges, or the
  model caps.
- M04 stays in progress. M04-T11 is still to do. M09 does not start.
- No rewrite of the 2 Dec Dynamo job row. This role cannot decrypt it.
  The status read shows the committee result for that row.
- Antero Midstream's filings after 2024 do not tag a capex concept.
  Those quarters stay unknown. This change does not invent a figure
  and does not start a fundamentals backfill.

## Files

```
docs/plans/2026-12-03-committee-review-fixes.md
docs/plans/2026-12-01-committee-decline-buy.md
docs/plans/08-investment-committee.md
contracts/roadmap.json
contracts/fundamentals.json
backend/lambda/engine/committee.py
backend/lambda/engine/committee_runtime.py
backend/lambda/engine/committee_prompts.py
backend/lambda/engine/job_runs.py
backend/lambda/engine/system_status.py
backend/lambda/engine/test_committee.py
backend/lambda/engine/test_committee_prompts.py
backend/lambda/engine/test_dashboard.py
backend/lambda/engine/test_fundamentals_pit.py
apps/admin_web/src/pages/CostsPage.tsx
apps/admin_web/src/pages/CostsPage.test.tsx
apps/admin_web/src/pages/RoadmapPage.tsx
apps/admin_web/src/lib/roadmapModel.ts
apps/admin_web/src/lib/roadmapModel.test.ts
```

`python3 scripts/sync-contracts.py` copies the contract edits.

## Invariants this change preserves

- A 503 or any other non-429 model error is still a transport failure,
  retried once on the later pass.
- A 429 does not increment that transport count. The chunk stops on
  the same company and the next tick tries it again.
- A schema-valid hold or avoid is stored as the model wrote it.
- A buy stays a buy when either year-on-year fact is missing, unknown,
  or not negative.
- M04 is not marked done.

## Behaviour

- The Costs page draws today's spend against the $8 rebalance-day cap.
- A 429 waits twenty seconds and tries the same call once, when this
  invocation still has time for the wait and the call. A second 429,
  or too little time to wait, stops the chunk. The company is not
  recorded as a transport failure.
- Conviction 3 is a hold. A serious backed objection is hold or avoid.
  It is not a buy.
- When a rebalance finishes, the existing `monthly_rebalance` run row
  is marked succeeded or failed. A row that is still partial is shown
  from the committee result when that result has finished.
- A universe rank is printed only when it is a number. The word
  unknown is not a rank.
- Capex also accepts the productive-asset tags the filings use when
  the property-plant tag is absent. The first tag that covers a period
  wins, so two tags for one period are not added.

## Done when

Engine unittest, ruff, and the admin unit tests pass. The Costs page
and the roadmap page are exercised in the browser. The decline-buy
plan no longer says the live DXC decision was avoid, and the M08 plan
no longer says the evaluation spent against the $8 cap.

## Rollback

Revert the commit. The next rebalance again counts a 429 as a failed
company, and the dashboard again leaves a finished rebalance partial.

## Open questions

None.
