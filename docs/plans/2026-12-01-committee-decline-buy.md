# Plan: Refuse a buy when both year-on-year figures are negative

**Status**: In progress
**Zone**: red

## Goal

The 1 Dec 2026 replay, after the year-on-year facts were on the sheet,
still bought DXC. The chair cited `F67 Revenue vs a year earlier:
-3.5%` and `F68 Operating income vs a year earlier: -20.6%` as backed
objections and bought at conviction 3. The bear's severity was fatal.
CF, with both figures positive, bought at conviction 4, which is what
that case expects. `committee_eval` failed on DXC. `monthly_rebalance`
was not started.

Add a contract rule. A chair decision of buy is refused when both
"Revenue vs a year earlier" and "Operating income vs a year earlier"
are present and both values are a negative percent. The model is told
this before it answers. A buy that still breaks the rule is retried
once, with a note that names both facts, both values, and says the
decision must be hold or avoid. A second buy is not stored as a buy.

The stored decision is avoid when the name is not held, and hold when
it is held. A holding is not sold by this rule. Avoid on a holding is
an exit, and this rule does not choose avoid for a holding. The chair
object records `buyRefused: true`. `invalid` stays false, so a refused
buy is not counted as a formatting failure.

`committee_eval` applies the same rewrite. The recorded DXC decision
must be avoid, not the model's buy and not invalid. CF stays a buy.

## Non-goals

- No edit to `contracts/committee.json` in the pull request that adds
  this plan. The contract edit waits for a separate yes.
- No change to the kill-criterion ranges.
- The rule does not fire when either fact is missing, unknown, or not
  a negative percent. One negative figure is not enough. Zero is not a
  decline.
- No `monthly_rebalance` and no M09. M08-T12 stays open.
- No forced sale of a holding.

## Files

The plan file is the only edit until the contract change is approved.
The approved change then touches:

```
contracts/committee.json
backend/lambda/engine/contracts/committee.json          (sync-contracts.py)
apps/admin_web/src/lib/contracts/generated.ts           (sync-contracts.py)
backend/lambda/engine/committee_schema.py
backend/lambda/engine/committee.py
backend/lambda/engine/committee_eval.py
backend/lambda/engine/committee_prompts.py
backend/lambda/engine/test_committee_schema.py
backend/lambda/engine/test_committee.py
backend/lambda/engine/test_committee_eval.py
backend/lambda/engine/test_committee_prompts.py
docs/plans/2026-12-01-committee-decline-buy.md
docs/plans/README.md
```

`contracts/committee.json` gains a `buyRefusal` object. The two fact
labels are the ones the sheet already prints. `sync-contracts.py`
copies the contract. The engine reads the labels from the contract.
It does not hardcode them.

## Invariants this change preserves

- A schema-valid hold or avoid is stored as the model wrote it.
- A buy stays a buy when either year-on-year fact is missing, unknown,
  or not negative.
- Kill-criterion ids and their allowed ranges stay as they are.
- An invalid chair reply is still avoid with `invalid: true`.
- A refused buy on a name the book does not hold writes no thesis.
- A refused buy on a holding stays a hold, so `positionEffect` is keep.

## Done when

This pull request is done when the plan is on `main` and the contract
is unchanged.

After a later yes, and only then: tests first, then the contract and
the engine. `python3 scripts/sync-contracts.py` and
`python3 scripts/check-contracts.py` pass. Engine unittest and ruff
pass. After Deploy Backend, `committee_eval` passes, DXC is avoid, and
CF is buy. One `monthly_rebalance` comes after that eval passes.
M08-T12 stays open until the owner has read the new cases.

## Rollback

Revert the commit that adds the rule. The next chair can buy a name
whose revenue and operating income are both down from a year earlier.

## Open questions

None. The yes that approves the contract edit also approves the shape
above, including hold rather than avoid for a holding.
