# Plan: Finding Alpha brief and job-failed mail on the kit

**Status**: In progress
**Zone**: yellow (`backend/lambda/engine/**` remaining files). Red paths listed
below are out of scope.

## Goal

Send `fa.brief.daily` and `fa.job.failed` through a copy of the LX Software
mail kit. Change only the subject and the From display name, plus kit
headers (`X-LX-Mail`, Auto-Submitted) and the internal footer. Keep the
brief body wording. Breaker trips stay on `cycle_alert.notify`.

| Id | Today subject | New subject | Template | From name |
| --- | --- | --- | --- | --- |
| `fa.brief.daily` | `[FA] {date} Daily Brief: {n} orders planned` | `[Finding Alpha] Daily brief {date}: {n} orders planned` | Digest | Finding Alpha |
| `fa.job.failed` | `findingalpha job {name} failed` | `[Finding Alpha] Jobs: {name} failed` | Notice | Finding Alpha |

A rebalance brief keeps a parallel area: `Rebalance brief {date}`. Quiet
days still say `no action`. Catalogue id stays `fa.brief.daily`.

## Non-goals

- `fa.breaker.tripped` and any edit to `backend/lambda/engine/breakers.py`
- `backend/infrastructure/**`, IAM, `ses:SendRawEmail`
- Evolve Sprouts, contracts except `roadmap.json`, hooks, deploy scripts
- Broker, orders, limits, kill switch, holds
- Gallery, samples, snapshots, or `ci_fixture` from the kit

## Files

- `docs/plans/2026-12-11-mail-kit-findingalpha.md` — this plan
- `backend/lambda/engine/mail_kit/` — nine files copied from
  `lx-software` `backend/lambda/admin/mail_kit/` on `main`:
  `__init__.py`, `model.py`, `brands.py`, `textutil.py`, `subjects.py`,
  `layout.py`, `render.py`, `build.py`, `send.py`
- `backend/lambda/engine/mail_kit.sha256` — SHA256 of those nine files
- `backend/lambda/engine/mail_outbound.py` — `MAIL_ENVIRONMENT`, SES v2
  client, `deliver` / `submit` that do not raise
- `backend/lambda/engine/job_mail.py` — `fa.job.failed` helper
- `backend/lambda/engine/brief.py` — subject shape
- `backend/lambda/engine/brief_email.py` — digest send through the kit
- `backend/lambda/engine/job_runs.py` — call `job_mail.notify_failed`
- Tests: `test_mail_kit.py`, `test_job_mail.py`, and subject / once-only
  updates in `test_cycle.py`, `test_brief_view.py`, `test_rebalance_chain.py`,
  `test_job_runs.py`
- `docs/plans/10-daily-cycle.md` — subject examples

## Invariants this change preserves

- Brief body wording stays. Kit layout wraps it.
- `send` / `submit` do not raise. A failed brief stays
  `{sent: False, reason: send_failed}`. `sendStartedAt` still blocks a retry.
- Job alerts remain once per Hong Kong day on `ALERT#{date}` / `job-{name}`.
- Breakers still call `cycle_alert.notify` with
  `findingalpha breaker {name}`.
- SES `FromEmailAddress` is the bare address. Display name is MIME From only.
- One send log line: catalogue id, SES id, recipient count. Never an address.
- Staging (`MAIL_ENVIRONMENT=staging`) prefixes `[staging]`. These two
  messages are internal, so recipients stay.
- IAM stays `ses:SendEmail` only. The kit uses SES v2 `send_email` with
  `Content.Raw`, the same API as today's `Content.Simple`.
- No real PII. Tests use `unittest` and `example.com`.
- `kill_switch.py` and `breakers.py` are not edited.

## Done when

- `python3 -m unittest discover -s backend/lambda/engine -p 'test_*.py' -v`
  covers new subjects, kit checksum, brief once-only, job-failed kit send,
  and `breakers.py` still calling `cycle_alert.notify`
- `python3 -m ruff check backend/lambda/engine`
- `git diff --name-only origin/main -- backend/lambda/engine/breakers.py`
  is empty
- Pull request against `main` lists the subject table and the commands

## Rollback

Revert the branch. Briefs and job alerts return to Simple send and the old
subjects. Breaker mail is unchanged either way.

## Open questions

If SES refuses `Content.Raw` under the existing `ses:SendEmail` grant, stop
and report. Do not edit infrastructure.
