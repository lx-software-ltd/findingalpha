# Plan: Committee replies must be JSON only

**Status**: Done. Prompt change shipped; live replies were still extra prose.
**Zone**: yellow

## Goal

The live analyst stops writing a chain of thought and then timing out
before a JSON object. T12 dry run of AM, DINO, and SEZL stored three
`analyst_invalid` shells. The archived replies start with "The user
wants me to act as an analyst…" and never become valid committee JSON.
`json_mode` was already on. Tighten the prompt: first character `{`,
no reasoning, placeholders that fail validation if copied.

## Non-goals

- No change to `maxOutputTokens` in `contracts/budgets.json` (red).
- Extra prose around a finished object still fails, as T07 specified.

## Files

```
backend/lambda/engine/committee_prompts.py
backend/lambda/engine/test_committee_prompts.py
```

## Invariants this change preserves

- Untrusted news and passages stay inside `<untrusted_data>`.
- Kill switches and budget checks are unchanged.
- A reply that is not one JSON object is still invalid.

## Done when

- `python3 -m unittest test_committee_prompts.py -v`
- After deploy, a new dry run stores bear and chair output, not three
  empty invalid analyst rows.

## Rollback

Revert the pull request.

## Open questions

If Large 4 still spends the 900-token cap on hidden reasoning, raise
`maxOutputTokens` in a red-zone change.
