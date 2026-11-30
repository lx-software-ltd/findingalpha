# Plan: Stop the analyst splitting risks into extra items

**Status**: Done. Eval `2026-11-30T12-23-01.848Z` scored 6 of 8. Follow-up: `2026-11-30-committee-eval-types.md`.
**Zone**: yellow

## Goal

Eval `2026-11-30T12-07-36.121Z` (after #150) called the models. HOLD
held, BURN avoided, ECHO bought. ODDS's analyst rejected, which is the
right direction, but listed 10 `risks` because the task said "List the
weakest facts in risks, with their ids" and the model put each id on
its own line. The validator allows 8. The retry note had no hint for
`risks`, so it would have said "risks is missing or malformed." No
retry archive was stored (likely a transport miss after the invalid
reply). Five of eight cases never got a chair reply.

Change the analyst task so each risk is one string that names the fact
id, and explain `risks` and `thesisBreakers` in the retry note.

## Non-goals

- No retry of failed transport calls. That is still a later plan.
- No fact sheet change.

## Files

```
backend/lambda/engine/committee_prompts.py
backend/lambda/engine/test_committee_prompts.py
docs/plans/2026-11-30-committee-eval-risks.md
docs/plans/2026-11-30-committee-eval-budget.md
docs/plans/README.md
```

## Invariants this change preserves

- The 8-item limit still comes from the contract.
- Untrusted text stays inside `<untrusted_data>`.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m ruff check backend/lambda scripts .cursor/hooks`
- After Deploy Backend: `committee_eval` archives a chair for all eight
  cases, and all eight pass.

## Rollback

Revert the pull request.

## Open questions

None.
