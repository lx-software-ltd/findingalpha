# Plan: Convert floats before DynamoDB writes

**Status**: In progress. Tests pass. Waiting on deploy for the retry.
**Zone**: yellow

## Goal

The first `committee_dry_run` failed after the doctrine pack and one
model call: DynamoDB rejected a Python `float` on the case row
(`composite` from the fact sheet, and later chair `threshold` values).
Convert floats to `Decimal` at the store, so committee (and every other
writer) can put numbers DynamoDB accepts.

## Non-goals

No change to fact-sheet formatting, prompts, or the kill-switch. No new
route.

## Files

- `backend/lambda/engine/store.py`
- `backend/lambda/engine/test_store.py`
- this plan

## Invariants this change preserves

- Kill switches still fail closed.
- JSON on the wire still uses numbers. `committee_api._plain` already
  turns `Decimal` back into int or float.
- Bools stay bools. Only `float` becomes `Decimal`.

## Done when

- `python3 -m unittest test_store.py -v` in `backend/lambda/engine`
- A new `committee_dry_run` of AM, DINO, SEZL finishes without that
  DynamoDB error

## Rollback

Revert the pull request. The leftover `COMMITTEE#` row from the failed
dry run stays and is unused.

## Open questions

None.
