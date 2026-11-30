# Plan: Integer scores and no empty bear refs

**Status**: Done. Eval `2026-11-30T12-37-42.729Z` fixed the string score. NWIN, HOLD, and BURN still failed on empty refs. Follow-up: `2026-11-30-committee-empty-refs.md`.
**Zone**: yellow

## Goal

Eval `2026-11-30T12-23-01.848Z` ran all eight cases. Six passed
(FALL, HOLD, DEBT, ODDS, SLID, ECHO). Two failed on reply shape:

- BURN (expected avoid): the analyst sent `"score": "1"` twice. The
  validator wants an integer. The retry said only "score is missing or
  malformed."
- NWIN (expected buy): the bear sent `refs: []` on objections about
  missing revenue and debt facts. The fixture only has F1, F2, and K1.
  Empty refs fail validation, so the chair never ran.

State in the rules that score and conviction are integers, not
strings; that every objection needs a ref; and that a missing figure
is not an objection. Explain those errors in the retry note.

## Non-goals

- No change to the validator.
- No fact sheet change.
- No retry of transport failures.

## Files

```
backend/lambda/engine/committee_prompts.py
backend/lambda/engine/test_committee_prompts.py
docs/plans/2026-11-30-committee-eval-types.md
docs/plans/2026-11-30-committee-eval-risks.md
docs/plans/README.md
```

## Invariants this change preserves

- Limits and types still come from the contract and the validator.
- Untrusted text stays inside `<untrusted_data>`.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m ruff check backend/lambda scripts .cursor/hooks`
- After Deploy Backend: `committee_eval` passes all eight cases.

## Rollback

Revert the pull request.

## Open questions

None.
