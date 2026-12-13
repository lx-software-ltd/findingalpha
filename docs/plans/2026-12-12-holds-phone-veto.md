# Plan: keep the Holds veto reachable on a phone

**Status**: Done. Merged in pull request 198.
**Zone**: yellow

## Goal

A pending hold can be vetoed from a 390px-wide window. The execute time
uses the same Hong Kong display as the rest of the admin console.

## Non-goals

- Do not change the veto request, the hold record, or the empty state.
- Do not replace the Holds table with `AdminDataTable`. The row contains
  a note field and a submit button, and the shared table hides columns
  on a phone. A scrolling wrapper keeps every column reachable. The wrapper
  is also `position-relative` so the screen-reader label stays inside it
  and does not widen the page.
- Do not change `.admin-main` overflow. Other pages rely on that clip.

## Files

- `apps/admin_web/src/pages/HoldsPage.tsx`
- `apps/admin_web/src/pages/HoldsPage.test.tsx`
- `apps/admin_web/e2e/smoke.spec.ts`

## Invariants this change preserves

- A veto still posts `{ note }` to `/v1/admin/holds/{holdId}/veto`.
- A non-pending row still has no veto form.
- The page still says when no holds are waiting.

## Done when

- The unit test expects `December 7, 2026 at 10:45pm HKT` and a
  `table-responsive` wrapper around the table.
- `npm run test:unit` in `apps/admin_web` passes.
- The Playwright phone project opens `/holds`, finds no page-level
  sideways scroll, and can scroll the wrapper until the note field
  (wider than 120px) and the Veto button sit inside the 390px viewport.
- `npm run dev:mock` at 390px: type a note, submit Veto, and see the
  row leave the pending state.

## Rollback

Revert this commit. No data migration.

## Open questions

None.
