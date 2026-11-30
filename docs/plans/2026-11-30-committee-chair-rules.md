# Plan: Tell the chair the contract rules

**Status**: Done. Dry run `2026-11-30T08-58-47.312Z` had valid chair output for all three. Follow-up: `2026-11-30-committee-chair-decision.md`.
**Zone**: yellow

## Goal

Dry run `2026-11-30T08-42-55.685Z` on Mistral Large 3 ran analyst, bear,
and chair for AM, DINO, SEZL. Every chair reply was valid JSON but failed
validation twice, so all three became invalid `avoid`:

- `citations` mixed F ids with K ids; the validator accepts K ids only.
- Kill-criterion thresholds were out of range: the fact sheet shows
  `roic` and `fcfMargin` as percentages, the contract wants fractions,
  and `compositeRankAbove` is a rank from 100 to 600, not the composite
  score.
- AM and DINO gave 4 or 5 qualitative kill criteria; the limit is 3.

The chair shape said only `<number>` and `<K id>`, and the retry said
`invalid: threshold, citations`. State the rules from
`contracts/committee.json` in the chair prompt, and explain each error
in the retry.

## Non-goals

- No change to `contracts/committee.json` (red) or to the validator.
- Analyst and bear prompts are unchanged.

## Files

```
backend/lambda/engine/committee_prompts.py
backend/lambda/engine/committee.py
backend/lambda/engine/test_committee_prompts.py
docs/plans/2026-11-30-committee-chair-rules.md
docs/plans/README.md
```

## Invariants this change preserves

- Rules come from the contract; nothing is hardcoded twice.
- Untrusted text stays inside `<untrusted_data>`; the rules sit outside it.
- `committee.py` stays at 498 lines.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m ruff check backend/lambda scripts .cursor/hooks`
- After Deploy Backend: a dry run on AM, DINO, SEZL has valid chair
  output, then `committee_eval` passes all five cases.

## Rollback

Revert the pull request.

## Open questions

None.
