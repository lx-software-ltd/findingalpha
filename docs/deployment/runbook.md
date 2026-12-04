# Paper runbook

Paper trading can propose and send orders to the Alpaca paper account. This page does not start real-money trading.

## Switches

`TradingEnabled` and `BriefEmailEnabled` are on in the stack parameters. `LeverageEnabled` stays off. `IngestEnabled` and `CommitteeEnabled` can stay on. The broker mode stays `paper`. There is no live host. Each switch also needs the matching **System** setting on, or it is still off.

## What a session does once trading is on

The schedules are in `backend/infrastructure/lib/schedules.ts`. While the trading switch is off, `reconcile`, `daily_check`, `execute_holds`, `post_trade`, `broker_setup`, and `broker_smoke` record `skipped_disabled` and send nothing.

`broker_setup` and `broker_smoke` also refuse unless the job params set `confirm` to true. On **System**, Run for `broker_setup` sends that confirm and opens the paper book. Do not run `broker_smoke` unless you mean to buy or sell one share of SPY.

## The monthly rebalance

`monthly_rebalance` runs on the first Saturday at 18:00 Hong Kong, after the 12:00 ingest and the 13:00 adjusted refresh. It screens, then the committee reviews the shortlist and the held names. The committee can take several `tick` runs to finish. When it ends, the engine sets the leverage level, builds the target book, and writes one order and one pending hold per trade. The holds execute at 09:45 New York on the next session, normally Monday. A `rebalance` brief lists the names entering and leaving.

Nothing is proposed while `tradingEnabled` is off or before `broker_setup` has opened the book. The brief then says so. After turning trading on, run `portfolio_propose` to propose the newest finished rebalance once. A held name with no active thesis is sold in full. `maxMonthlyTurnover` (0.25) caps new money once the book is invested. A book that is still in cash (5% invested or less) may fill on the first rebalance.

## The morning brief

`brief_compile` (13:15 Hong Kong, Tuesday to Saturday) builds the brief for the previous New York session from records. `brief_send` (13:30) sends it once, if `briefEmailEnabled` is on and the stack has a sending domain and a recipient. The brief shows weights and percentages, never dollar amounts. Sections: planned holds, the last session's orders, portfolio returns, the watch list, and the system (failed jobs, breakers, switches that are off, days of paper trading, model spend).

## How to veto

`GET /v1/admin/holds` lists the holds. `POST /v1/admin/holds/{holdId}/veto` with an optional `note` vetoes a pending hold. A veto cannot be undone, and a hold whose order was already sent returns 409. The Holds page lists them and can veto a pending one. The Briefs page lists sent briefs.

## When something looks wrong

A tripped breaker is on the Gate page. Reset needs a note of at least 10 characters, and the cause has to have cleared. `drawdown_halt` is the exception: the owner chooses, and the note says why. Sales still run when only a buy breaker is tripped. While `drawdown_halt` is the only buy block, a buy paid for by sales in the same batch is allowed; a buy that needs new cash is not. A ledger mismatch blocks sales too.

The engine may send only from `brief@<domain>`, and only when `MailSendingDomain` is set. A brief is sent when that identity is verified, the stack parameter is on, and the **System** setting is on. A brief whose send failed records `sendError` and is not sent again. Turn the setting off on **System** to stop mail without a deploy.
