# Plan: Stale trailing figures and the displayed schedules

**Status**: Implemented
**Zone**: red for `contracts/jobs.json`, because the owner asked on 5 Dec 2026 to fix the schedule the System page shows. Yellow for the trailing-figure age in the engine.

## Goal

A trailing figure whose period ended more than 450 days before the as-of date is missing, the same age already used for a share count. The System page shows the Saturday 13:00 refresh and the first-Saturday 18:00 rebalance that EventBridge already runs.

## Non-goals

- Replacing a quarterly fact with a year-to-date residual. Antero Midstream's third-quarter operating income is the quarterly fact in the filing, and it adds up to the nine-month total.
- Changing which names a committee hold may buy.
- Deploying. The live page keeps the old text until the engine is deployed.
- Rerunning the screen or the committee.

## Files

- `backend/lambda/engine/fundamentals_pit.py`: age check on the trailing figure.
- `backend/lambda/engine/snapshot.py`: pass the as-of date.
- `backend/lambda/engine/ingest_fundamentals.py`: the coverage count uses the same age.
- `contracts/jobs.json`: the two cron strings.
- `docs/plans/reference.md`: the same two rows.

## Invariants this change preserves

- A trailing figure with no as-of date is unchanged, so the existing arithmetic tests stay put.
- A figure that ended within 450 days is unchanged.
- The broker, the holds, and the rank rules are untouched.

## Done when

- `python3 -m unittest backend.lambda.engine.test_fundamentals_pit backend.lambda.engine.test_snapshot backend.lambda.engine.test_ingest_fundamentals` from the engine directory, as `python3 -m unittest test_fundamentals_pit test_snapshot test_ingest_fundamentals`.
- `python3 -m ruff check backend/lambda scripts .cursor/hooks`
- `python3 scripts/sync-contracts.py` and `python3 scripts/check-contracts.py`

## Rollback

Revert the pull request. No schedule in AWS changes, because the cron strings are the copy the page reads.

## Open questions

None. 450 days is the share-count age. The cron strings match `backend/infrastructure/lib/schedules.ts`.
