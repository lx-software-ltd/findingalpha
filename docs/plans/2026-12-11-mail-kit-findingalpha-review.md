# Plan: Finding Alpha mail kit review fixes

**Status**: Ready
**Zone**: red

The engine role and the engine environment are red infrastructure.
The request to fix every review finding is the approval to write
those two spots. `breakers.py` stays untouched.

## Goal

EngineFn can send the kit's raw MIME. A production synth sets
`MAIL_ENVIRONMENT` to production. Staging is the CDK context
`mailEnvironment=staging` and nothing else. Job-send failures report
`send_failed`. The stored SES detail has no mailbox. The rebalance
brief test sends through the kit.

## Non-goals

- Breaker mail. It keeps `ses:SendEmail` and `Content.Simple`.
- `ses:SendBulkEmail`.
- Deleting `brief.render_text` or `brief.render_html`.

## Files

- `backend/infrastructure/lib/ses-send.ts`
- `backend/infrastructure/lib/functions.ts`
- `backend/infrastructure/test/findingalpha-stack.test.ts`
- `backend/lambda/engine/mail_kit/send.py` and `mail_kit.sha256`
- `backend/lambda/engine/job_mail.py`
- `backend/lambda/engine/test_job_mail.py`
- `backend/lambda/engine/test_brief_view.py`
- `backend/lambda/engine/test_rebalance_chain.py`
- `docs/plans/10-daily-cycle.md`

## Invariants this change preserves

- The bare address is `FromEmailAddress`.
- Production mail is not prefixed `[staging]`.
- A job alert is still recorded before the send.
- Breaker mail does not import `job_mail`.

## Done when

Engine unit tests, `mypy` on the engine tests, `ruff`, and
`npm test` in `backend/infrastructure` pass. `git diff` for
`breakers.py` is empty.

## Rollback

Revert this commit. The engine role returns to `ses:SendEmail` only.

## Open questions

None.
