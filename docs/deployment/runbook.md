# Paper runbook

Trading stays off until the owner turns it on. This page does not start real-money trading.

## Switches

`TradingEnabled`, `LeverageEnabled`, and `BriefEmailEnabled` stay off. `IngestEnabled` and `CommitteeEnabled` can stay on. The broker mode stays `paper`. There is no live host and no live secret in this build.

## What a session does once trading is on

The schedules are in `backend/infrastructure/lib/schedules.ts`. While the trading switch is off, `reconcile`, `daily_check`, `execute_holds`, `post_trade`, `broker_setup`, and `broker_smoke` record `skipped_disabled` and send nothing.

`broker_setup` and `broker_smoke` also refuse unless the job params set `confirm` to true. Do not set that until the owner is watching. The smoke job buys or sells one share of SPY. It is not part of this build's run.

## When something looks wrong

A tripped breaker is on the Gate page. Reset needs a note of at least 10 characters, and the cause has to have cleared. `drawdown_halt` is the exception: the owner chooses, and the note says why. Sales still run when only a buy breaker is tripped. A ledger mismatch blocks sales too.

The email identity is still owner task O16. The engine may send only from `brief@<domain>`, and only when `MailSendingDomain` is set. No brief is sent until the identity is verified and `BriefEmailEnabled` is on.
