# Plan: remove unused admin and engine code

**Status**: Done. Merged in pull request 197.
**Zone**: yellow

## Goal

Delete symbols and styles that nothing in the repository calls, so the
admin console and the engine keep only the paths that run.

## Non-goals

- Do not edit red-zone files (`orders.py`, broker modules, infrastructure,
  contracts, deploy workflows).
- Do not delete generated contract copies, planned broker methods, or the
  brief text/HTML renderers the mail-kit plan still keeps.
- Do not merge the job registry with `contracts/jobs.json`. That is a
  design change, not a deletion.
- Do not change how live pages format dollars.

## Files

- `backend/lambda/engine/http_common.py` — drop unused cursor codecs.
  Leave `_require_admin` as it is.
- `backend/lambda/engine/openrouter_client.py` — drop `ChatCompletion.cost_usd`.
  Callers already read `usage["cost"]`.
- `apps/admin_web/src/components/LazyPage.tsx` and `RouteErrorBoundary.tsx`
- `apps/admin_web/src/components/ui/MoneyAmount.tsx` and `AdminKpiAmounts`
- `apps/admin_web/src/lib/formatDisplay.ts` money helpers and `formatDateUtc`
- `apps/admin_web/src/lib/currencies.ts`
- `apps/admin_web/src/hooks/useSettings.ts` — drop the unused query hook.
  Keep `usePutSettings` and the `Settings` type.
- `apps/admin_web/src/lib/mock/isAdminMockEnabled.ts` and `setMockStaging`
- `apps/admin_web/package.json` — drop unused `remark-gfm`
- Admin CSS rules whose class names never appear in a component

## Invariants this change preserves

- Admin routes, mock fixtures, and settings writes stay as they are.
- Hong Kong time display stays on `formatDateTimeHKT`.
- OpenRouter calls still request usage and still store `usage["cost"]`.
- `_require_admin` and every money-path module stay untouched.
- Table and shell layout rules that match live class names stay.

## Done when

- `python3 -m unittest test_http_common.py test_openrouter_client.py` in
  `backend/lambda/engine` passes.
- `python3 -m ruff check backend/lambda/engine/http_common.py backend/lambda/engine/openrouter_client.py` passes.
- `npm test` and `npm run lint` in `apps/admin_web` pass.
- `npm run dev:mock` still loads the roadmap, system, costs, and portfolio pages.

## Rollback

Revert this commit. No data migration and no contract change.

## Open questions

None. Symbols were kept when a plan, a test, a generated contract check,
or a red-zone file still referred to them.
