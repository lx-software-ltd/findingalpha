# Plan: data precision review fixes

**Status**: In progress. The owner asked for the review findings to be fixed.
**Zone**: yellow for the engine. Red for the formula text in `contracts/methodology.json`, already accepted with the register change on 4 December 2026.

## Goal

Make the register, the gate, beta, share issuance, the 8-K lookup, and the split window match what the code claims.

## Non-goals

- No new backtest run and no production write. The stored 2017–2026 run stays the reference until someone reruns the job.
- No change to broker, orders, limits, leverage, the kill switch, breakers, or holds.

## Files

- `contracts/methodology.json` and the provisional memo
- `backend/lambda/engine/methodology.py`, `gate.py`, `backtest_job.py`
- `backend/lambda/engine/snapshot.py`, `factors_trend.py`, `market_files.py`, `screen.py`, `backtest.py`
- `backend/lambda/engine/filing_items.py`, `ingest_fundamentals.py`, `ingest_jobs.py`
- `docs/plans/data-precision-followups.md`

## Invariants this change preserves

- A missing input stays empty, except the two accepted zero rules.
- Reported factors stay out of the composite.
- Market cap still uses the cover count or the cap-over-price fallback.
- A failed or skipped 8-K lookup does not fail the day.

## Done when

Engine unit tests, the contract check, Ruff, and mypy on `backend/lambda/engine` pass.

## Rollback

Revert the commits on this branch.

## Open questions

None. The owner asked for every review finding to be fixed.
