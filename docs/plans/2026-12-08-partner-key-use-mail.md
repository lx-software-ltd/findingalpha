# Plan: Partner key use mail

**Status**: Landed in this change
**Zone**: yellow for the handler. The invoke permission is infrastructure, approved for this report.

## Goal

A partner-key request on this API reports one use to the LX Software mailer. The mail is the existing `Partner key used` message. This repository does not send it.

## Non-goals

- Editing the authorizer. Its result is cached, so a later use would be hidden.
- Sending mail from this account.
- Copying the recipient, the subject, or the 10-minute window into this repository.

## Files

- `backend/lambda/engine/partner_key_notify.py`
- `backend/lambda/engine/public_api.py`
- `backend/lambda/engine/test_partner_key_notify.py`
- `backend/infrastructure/lib/functions.ts`

## Invariants this change preserves

- A partner request still returns its current status when the report cannot be delivered.
- The report names the key id. It does not contain the bearer token.
- An empty `PARTNER_KEY_NOTIFY_FUNCTION` reports nothing, so unit tests make no AWS call.
- The authorizer, the write checks, and the stored digest stay as they are.

## Done when

`python3 -m unittest test_partner_key_notify.py -v` in `backend/lambda/engine` shows a report for an allowed use and a denied use, and no report when the function name is unset. `npm test` in `backend/infrastructure` shows the admin function may invoke the SSM parameter `/lxsoftware/partner-key-notify-function-arn`.

## Rollback

Revert the commit. This API stops reporting. The mailer and its quiet window stay.

## Open questions

Deploy the LX Software stack first. This stack's deploy stops when that parameter does not exist yet.
