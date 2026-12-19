# CI/CD & DevSecOps AUDIT

Scope: `.github/workflows/{ci,contract,release,security,dependabot-locks}.yml`, `dependabot.yml`,
`.semgrep`, `.pre-commit-config.yaml`, `.gitleaksignore`, and branch protection via `gh api`
(read-only). Score 84.

## Workflows

- **ci.yml** — path-filtered `changes`; `fast` (lint, strict mypy, 7 import contracts, unit+security
  incl. openapi.json check); `integration` (real PG16 + Toxiproxy, full suite + coverage gate,
  uploads junit/coverage); `integration-kafka` (reliability suite on PG and a real Kafka broker);
  `stacks` (split-smoke, live-infra, pq-smoke); `manifests` (kustomize build + OpenTofu fmt/
  validate, no state); `dashboard` (typecheck, tests, npm audit, build); `e2e` (Playwright on the
  full Compose stack); `ci-ok` aggregate gate. Concurrency cancels superseded runs. Good coverage.
- **contract.yml** — v1 signatures verified against the **official** Standard Webhooks libraries in
  Python/JS/Go (pinned 1.4.2); v2a and ML-DSA-65 against spec verifiers in JS and Go. Strong
  interoperability gate.
- **security.yml** — Semgrep (registry + custom SQL rule, with a rule self-test), Bandit (high),
  pip-audit (app + lockfile), Trivy image scan (backend/dashboard/backup), Trivy config scan
  (Dockerfiles/K8s/OpenTofu), gitleaks (full history, redacted), and a signed-in **OWASP ZAP** API
  scan against `openapi.json` with a throwaway stack. Weekly schedule for new CVEs. Comprehensive.
- **release.yml** — builds backend/dashboard/backup, SPDX SBOM via Syft, **keyless cosign** sign +
  attest + verify with an identity regex restricted to `release.yml@refs/(heads/main|tags/v.*)`;
  then renders the release overlay with the verified digests as an artifact. Builds (not pushes) on
  PRs. Good supply-chain posture.
- **dependabot-locks.yml** — regenerates hash-pinned lockfiles with `uv` on Dependabot pip PRs,
  split into a read-only `resolve` job and a write `push` job with `persist-credentials: false` and
  no code execution in the push — a careful privilege split.

## Hardening observed

- Actions are **commit-SHA pinned** (e.g. `actions/checkout@3d3c42e…`), not float tags.
- `permissions:` minimised per workflow (`contents: read` default; release adds `packages: write`,
  `id-token: write` for OIDC signing; dependabot-locks uses `{}` then per-job grants).
- `default_workflow_permissions: read`, `can_approve_pull_request_reviews: false` (repo setting).
- Secret scanning + push protection **enabled**; gitleaks ignores only documented test fixtures.
- Pre-push git hook runs the fast check in Docker locally.

## Branch protection (`main`, verified via API)

- `enforce_admins: true`, no force-push, no deletion, PR required.
- **11 required checks:** `ci-ok, signatures, semgrep, python, gitleaks, zap, trivy (×3),
  images (backend), images (dashboard)`.
- **Gaps:** `required_approving_review_count: 0` (no human review required — a solo-maintainer
  choice, but means CI is the only gate); `images (backup)` is **not** a required check though it is
  built and signed; `strict` (up-to-date-before-merge) is false; no rulesets; **no deployment
  environments or approvals** (`environments` empty) — there is no gated deploy, staging, rollback,
  or post-deploy verification stage because there is no deployment target yet.
- `sha_pinning_required: false` at the org/repo setting (pinning is done by convention in the YAML,
  not enforced by policy).
- **Dependabot alerts are disabled** on the repo (`dependabot_security_updates: disabled`; alerts
  API returned 403); Dependabot *version* updates are configured, but the security-alert channel is
  off. (UNVERIFIED whether intentional.)

## Assessment

For a solo-maintained public project this is an exemplary pipeline: multi-language signature
contracts, SBOM + signing + verification, broad SAST/DAST/secret/dep scanning, and a self-testing
Semgrep rule. The real DevSecOps gap is **deployment**: there is no environment/approval/rollback/
post-deploy stage, `images (backup)` isn't required, human review isn't required, and Dependabot
security alerts are off. These matter once a real deploy target exists; today they are latent.
