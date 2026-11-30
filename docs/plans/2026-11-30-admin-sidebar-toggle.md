# Plan: Hide and show the admin navigation rail

**Status**: Draft
**Zone**: yellow (`apps/admin_web/src/**`). This plan file is `docs/**`.

## Goal

From the `md` breakpoint up, one control hides the left navigation rail
and shows it again. Hiding it gives the page the width the rail was
using, including past the 1180px content cap. The choice is remembered
in `localStorage`.

## Non-goals

- No change below 768px. The top bar and the slide-over drawer stay
  the phone navigation.
- No extra icon-only mode. From 768px to 991px the rail is already
  icons only while it is visible.
- No keyboard shortcut.
- No change to routes, auth, tokens, contracts, or `adminNav.ts`.
- No animation.

## Approach

Today `.admin-sidebar` is hidden below 768px, a 4.5rem icon rail from
768px to 991px, and a 15.5rem labeled rail from 992px. `.admin-content`
is capped at 1180px. Nothing dismisses the rail.

Add `is-sidebar-hidden` on `.admin-shell`.

- At `min-width: 768px`, that class sets `.admin-sidebar` to
  `display: none` and removes the `max-width` on `.admin-content`.
  Padding stays. Below 768px the class changes nothing, so a stored
  preference cannot remove the phone menu.
- While the preference is hidden, the sidebar element also gets
  `hidden` and `inert`. Bootstrap's `[hidden]` rule wins over the
  rail's `display: flex`. The phone drawer is a different element, so
  it still opens.
- One button at the top of `.admin-content`, with classes
  `btn btn-outline-secondary btn-sm d-none d-md-inline-flex`. Its
  accessible name is "Hide navigation" while the rail is showing and
  "Show navigation" while it is not. `aria-expanded` is true while the
  rail is showing. `aria-controls` is the sidebar id. The icon is
  `bi-layout-sidebar-inset` to hide and `bi-layout-sidebar` to show.
  A short margin separates the button from the page title.
- State lives in `AuthenticatedShell`. The initial value is
  `localStorage.getItem(key) === "1"`. The key is
  `${storageKeyPrefix}_sidebar_hidden`
  (`fa_admin_sidebar_hidden`). A toggle writes `"1"` or removes the
  key. A thrown storage error is ignored and the on-screen state still
  changes. Any stored value other than `"1"` means shown.
- `sessionStorage` stays the Cognito session store.

The content cap moves with the rail. On a 1280px window the rail is
what limits the page. On a wider window the 1180px cap would leave the
recovered pixels empty. The cap returns when the rail is shown, so the
current reading width stays.

## Files

- `apps/admin_web/src/components/AuthenticatedShell.tsx`
- `apps/admin_web/src/components/AuthenticatedShell.test.tsx` (new)
- `apps/admin_web/src/styles/shell.css`
- `apps/admin_web/e2e/smoke.spec.ts`
- `docs/plans/2026-11-30-admin-sidebar-toggle.md`
- `docs/plans/README.md`

## Invariants this change preserves

- The phone drawer, backdrop, Escape, focus return, and
  `body.admin-nav-open` scroll lock stay as they are.
- With the storage key absent, the rail matches today's widths.
- Sign out stays on the rail and in the phone drawer.
- Nav items stay in `adminNav.ts`.
- Bootstrap 5 only. No Tailwind.
- Tokens stay in `sessionStorage`. The new key holds no email, name,
  or token.
- The page still must not grow a horizontal scrollbar.

## Done when

Tests first, then the shell.

- `npm run test:unit` in `apps/admin_web`.
- `npm run lint` in `apps/admin_web`.
- `npm run test:e2e` in `apps/admin_web`.
- `npm run dev:mock`, then in the browser: hide the rail, confirm the
  page is wider, reload and confirm it stays hidden, show it again,
  and open the phone drawer at a narrow width.

The shell test covers: shown by default; hide sets `hidden` on the
rail, the button name, and `localStorage`; show clears the key; an
initial `"1"` renders hidden; any other stored value renders shown; a
throwing `setItem` still toggles the rail.

The smoke test, desktop project: hide, the System link is not visible,
the content is wider, show, the System link is visible, and the page
does not overflow. Phone project: the hide button is not visible and
the drawer still opens. Tablet project: hide removes the rail and the
page does not overflow.

## Rollback

Remove the button, the class, the storage reads, and the tests. A
leftover `fa_admin_sidebar_hidden` key is unused.

## Open questions

None. The rail hides completely, and the 1180px cap lifts only while
it is hidden.
