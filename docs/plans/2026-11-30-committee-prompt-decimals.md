# Plan: Render stored committee cases as plain numbers

**Status**: Done. Dry run `2026-11-30T08-42-55.685Z` reached bear and chair. Follow-up: `2026-11-30-committee-chair-rules.md`.
**Zone**: yellow

## Goal

The first dry run on Mistral Large 3 (`2026-11-30T08-07-00.709Z`) wrote
three valid analyst cases, then failed at the debate with `Object of type
Decimal is not JSON serializable`. The bear and chair prompts embed the
analyst case read back from DynamoDB, where numbers are `Decimal`.
Render those numbers as `int` or `float` when building the prompt.

## Non-goals

- No change to `store.get`; other callers keep `Decimal`.
- No change to `committee.py`, which is at its line ceiling.

## Files

```
backend/lambda/engine/committee_prompts.py
backend/lambda/engine/test_committee_prompts.py
docs/plans/2026-11-30-committee-prompt-decimals.md
docs/plans/README.md
```

## Invariants this change preserves

- Untrusted text stays inside `<untrusted_data>`.
- Any other non-JSON type still raises.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m ruff check backend/lambda scripts .cursor/hooks`
- After Deploy Backend: `committee_dry_run` on AM, DINO, SEZL stores
  bear and chair output.

## Rollback

Revert the pull request.

## Open questions

None.
