# FRONTEND AUDIT

Scope: `dashboard/` (Next.js 16 App Router, React 19, TypeScript). Evidence: source reading, the
`dashboard` CI job (typecheck, 33 unit tests, npm audit, build) and the `e2e` Playwright job (9
tests), both reported passing by the authors and consistent with the code.

## Architecture & auth flow (score 82)

- **Token handling is correct and the strongest part.** Access/refresh tokens live in HttpOnly,
  Secure, SameSite=Strict cookies set server-side (`lib/session.ts`); page scripts never see them.
  All browser calls go through `/api/proxy/[...path]`, which injects the bearer token server-side
  and refreshes once on 401. The refresh cookie is correctly scoped to `/api`; `clearSession`
  deletes each cookie at its own path. Parallel-401 refresh de-duplication avoids tripping reuse
  detection (unit-tested, `session.test.mjs`).
- **CSRF:** writes require an `x-dashboard: 1` header a cross-site form cannot set, plus
  SameSite=Strict cookies; the portal uses a double-submit CSRF cookie echoed as `x-csrf-token`.
  Sound.
- **Path traversal:** `buildProxyPath` rejects `.`/`..`/slashes/encoded dots/control chars, with
  triple-decode defence; unit-tested.
- **Authorization:** client-side `canWrite`/`isManager` gate controls only; the API is the real
  boundary and refuses a viewer's writes (e2e `an invited viewer … the API refuses their writes`).
  This is the right design (recorded as informational P2-07).

## XSS / headers (score good)

- No `dangerouslySetInnerHTML`, no `eval`, no `localStorage`/`sessionStorage` use (grep confirmed).
  React escaping + JSON rendering only; message bodies shown via `JSON.stringify` in `<pre>`.
- CSP set in `next.config.mjs`: `default-src 'self'`, `frame-ancestors 'none'`, `base-uri 'none'`,
  `form-action 'self'`, plus `X-Content-Type-Options`, `Referrer-Policy: no-referrer`,
  `poweredByHeader: false`. Note: `script-src`/`style-src` include `'unsafe-inline'` (Next.js
  requirement) — a minor CSP weakening, acceptable but worth a nonce-based tightening later.

## UX (score 78)

- Covers every V2 screen: apps, endpoints (http/s3/kafka with per-kind fields; credentials never
  re-shown, uncontrolled inputs so they never enter React state), event types + JSON schema, inbound
  sources, messages/attempts with a live SSE stream, bulk replay with task polling, members/invites,
  API keys, usage with an inline SVG bar chart + CSV export, tenant settings, audit log, and the
  customer portal.
- Accessibility: `role="alert"`/`role="status"`, `aria-label`s on row actions and the chart,
  semantic tables. Reasonable but not audited against WCAG; no automated a11y check in CI.
- Gaps: loading states are mostly a bare "Loading…"; empty states are plain empty tables; error
  surfaces are single-line; no error boundary components; minimal responsive styling (functional,
  not polished). These are quality, not correctness, issues.

## Secrets in UI

Created keys/secrets/invitation codes are shown once in a `secret mono` block with "shown once"
copy; the `ShownOnce` component clears on unmount. The `before-hydration` e2e test confirms a form
submitted before hydration does not leak the password/invitation code into the URL (FR-OPS-07) —
a genuinely thoughtful detail.

## Dependencies & build

Next ^16, React ^19, TypeScript ^7; `npm ci` + `npm audit --omit=dev --audit-level=high` in CI;
standalone output image. No runtime data libraries beyond React/Next — small surface.

## Verdict

The frontend is correct where it matters (token custody, CSRF, path-traversal, server-side authz)
and functional across all features; its weaknesses are UX polish and the absence of an automated
accessibility gate — none of which gate production. No frontend finding rises above P3.
