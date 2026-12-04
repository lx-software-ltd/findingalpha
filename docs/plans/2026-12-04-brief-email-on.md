# Plan: Turn BriefEmailEnabled on

**Status**: Approved (owner said go in chat on 4 Dec 2026)
**Zone**: red (`backend/infrastructure/params/production.json`)

## Goal

Turn the stack parameter `BriefEmailEnabled` on so the morning brief can send, after the SES permission is deployed and the sending domain and recipient are set. Trading stays off.

## Non-goals

- `TradingEnabled` and `LeverageEnabled` stay false.
- The CloudFormation parameter default stays `false`.
- Flipping the runtime **System** setting from this machine. That still needs the dashboard.

## Files

- `backend/infrastructure/params/production.json`: `findingalpha:BriefEmailEnabled` is `"true"`.
- `docs/deployment/runbook.md` and `docs/plans/reference.md`: the switch is on in the params file.

## Invariants this change preserves

- Email still fails closed until the **System** setting `briefEmailEnabled` is also on.
- No order is proposed or sent. `TradingEnabled` stays false.
- The sender is still `brief@<MailSendingDomain>`.

## Done when

- The params file has `"true"`.
- `python3 -m json.tool` accepts the file.
- Infrastructure Jest still passes: the CloudFormation default remains `false`.

## Rollback

Set `"findingalpha:BriefEmailEnabled": "false"` and deploy, or turn the **System** setting off.
