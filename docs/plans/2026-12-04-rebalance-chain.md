# Plan: Rebalance chain and the daily brief

**Status**: Implemented
**Zone**: red (`holds.py`). The owner approved this build in chat on 4 Dec 2026, without turning a switch on.

## Goal

Finish M10-T03 and the engine half of M10-T05. When a monthly rebalance committee run ends, the engine sets the leverage level, builds the target book, proposes orders, and holds them for the next session. It then compiles a `rebalance` brief. `portfolio_propose` runs the same stages by hand. `brief_compile` and `brief_send` build and send the daily brief from records.

## Non-goals

- Turning `TradingEnabled`, `LeverageEnabled`, or `BriefEmailEnabled` on.
- The SES permission, schedules, and routes (M10-T06). That plan is `2026-12-04-ses-send.md`, waiting for approval.
- The Holds and Briefs pages (M10-T07).
- Missed-brief and breaker alerts (M11-T03).

## Files

- `backend/lambda/engine/rebalance_chain.py` (new): stages 3 to 6.
- `backend/lambda/engine/brief_view.py` (new): the daily brief view from records.
- `backend/lambda/engine/brief.py`, `brief_email.py`: every section in the text and HTML, an SES sender, and a stored brief that keeps its send marks.
- `backend/lambda/engine/trading_jobs.py`: `portfolio_propose`, `brief_compile`, `brief_send`.
- `backend/lambda/engine/committee.py`: the end of a rebalance run calls the chain.
- `backend/lambda/engine/committee_runtime.py`: held names come from the ledger.
- `backend/lambda/engine/portfolio.py`: a `pass` thesis does not open a position.
- `backend/lambda/engine/holds.py` (red): `supersede`.
- Tests: `test_rebalance_chain.py`, `test_brief_view.py`, `test_portfolio.py`.

## Invariants this change preserves

- No order is proposed while `tradingEnabled` is off or before the book is opened.
- A batch is proposed once. A second run of the same committee run changes nothing.
- Every buy has a thesis id. A held name with no active thesis is sold in full.
- Buys are dropped when the drawdown halt or a buy breaker is set. Sales still go ahead.
- Orders are still sent only by `execute_holds` and `tick`, after the hold window.
- The brief carries no dollar amounts, and every value in the HTML is escaped.
- A brief is sent at most once. Compiling it again keeps `sendStartedAt` and `sentAt`.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py'`
- `python3 -m mypy --ignore-missing-imports .` and `python3 -m ruff check .` in `backend/lambda/engine`
- `python3 -m bandit -r backend/lambda -x '**/test_*.py'`

## Rollback

Revert the pull request. With `TradingEnabled` off nothing here writes an order.

## Open questions

- `maxMonthlyTurnover` is 0.25, so the first rebalance from cash invests about a quarter of equity. Raising it for the first month is a register change for the owner.
