# Plan: Tell the chair what buy, hold, and avoid mean

**Status**: Done. `committee_eval` `2026-11-30T09-18-59.733Z` passed 5 of 5. The first rebalance then bought 21 of 25 and avoided none. Follow-up: `2026-11-30-committee-judgement.md`.
**Zone**: yellow

## Goal

`committee_eval` `2026-11-30T09-06-27.667Z` on Mistral Large 3 passed 3
of 5. The chair answered `avoid` on every case, so NWIN (expected `buy`)
and HOLD (expected `hold`) failed. The chair task said "Prefer avoid
when the bear's strongest objection is unanswered", but the analyst
never replies to the bear, so every objection is unanswered. On NWIN
the bear's objections cited no contrary fact ("persistence not
empirically validated") and still decided the case. The task never
said when to hold.

In dry run `2026-11-30T08-58-47.312Z` the DINO chair also repeated a
bear claim that net debt was rising when the cited facts show it
falling.

Replace the chair task with a definition of each decision: check each
objection against the facts it cites; `buy` when returns and cash flow
are clearly above the sector median, the doctrine supports owning it,
and no remaining objection is backed by a fact; `hold` near the median;
`avoid` on a fact-backed serious problem.

## Non-goals

- No change to the validator, the contract, or the eval fixtures.
- Analyst and bear prompts are unchanged. No rebuttal round.

## Files

```
backend/lambda/engine/committee_prompts.py
backend/lambda/engine/test_committee_prompts.py
docs/plans/08-investment-committee.md
docs/plans/2026-11-30-committee-chair-decision.md
docs/plans/2026-11-30-committee-chair-rules.md
docs/plans/README.md
```

## Invariants this change preserves

- Untrusted text stays inside `<untrusted_data>`; the task sits outside it.
- The validator still requires a K citation, two F refs, and a kill
  criterion for a `buy`.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m ruff check backend/lambda scripts .cursor/hooks`
- After Deploy Backend: `committee_eval` passes all five cases.

## Rollback

Revert the pull request.

## Open questions

None.
