# INFRASTRUCTURE AUDIT — Docker, Kubernetes, OpenTofu

Scope: `docker-compose*.yml`, `infra/caddy`, `infra/postgres`, `infra/backup`, `infra/k8s/**`,
`infra/terraform/*`, `scripts/*`. Evidence: source reading, the `manifests`/`stacks` CI jobs, and
one reproduced front-proxy client-IP test. Cluster bring-up, KEDA scaling and admission were **not**
exercised in this audit (no cluster) — those rely on the authors' documented trials and are labelled
UNVERIFIED.

## Docker / Compose (score 88)

- **Images:** multi-stage, runtime is `gcr.io/distroless/cc-debian13:nonroot` digest-pinned, UID
  65532, `PYTHONDONTWRITEBYTECODE`, read-only root FS, `cap_drop: [ALL]`, tmpfs for metrics. Backend
  image verified **byte-identical** to the source tree (149/149 files). Dashboard standalone image.
  All base images SHA-pinned across every compose file.
- **Compose main stack:** postgres and caddy published on `127.0.0.1` only; api/worker/receiver
  publish nothing; secrets via Compose `secrets:`; healthchecks on postgres and worker; sensible
  `depends_on` with `service_completed_successfully` for migrate. Valkey ephemeral, LRU-capped.
- **Split stack:** every hop over mutual TLS from an internal CA issued by a `certs` bootstrap
  service into per-service volumes; `backend_net` is `internal: true` (no internet for workers/APIs/
  DB); only the egress proxy straddles `egress_net`. Strong zero-trust shape.
- **Front proxy (Caddy):** 270,336-byte body cap before the API, HSTS, `-Server`, `/metrics`
  returns 404 (never forwarded), JSON 413 error body. **Reproduced:** a client-supplied
  `X-Forwarded-For` is replaced with the peer IP; only `CF-Connecting-IP` from a private peer is
  trusted — matches the documented requirement that the TLS terminator must set it. Correct.
- **Caveat:** the default Compose stack uses plain intra-network connections (documented) and has no
  image-admission check (only the K8s release overlay does). **P1-01** (egress proxy error handling)
  manifests in the split/K8s topologies.

## Kubernetes (score 80, confidence Low)

- **Base manifests are thorough:** StatefulSet postgres with TLS-only + custom `pg_hba`, Valkey
  TLS-only, migrate Job, partitions/ingestion/management/egress/worker/dashboard/caddy Deployments,
  all `automountServiceAccountToken: false`, `runAsNonRoot`, `readOnlyRootFilesystem`,
  `seccompProfile: RuntimeDefault`, `cap_drop: ALL`, mTLS certs per pod, resource limits. Readiness
  probes use an exec that presents a client cert (the kubelet cannot).
- **Network policies:** default-deny ingress+egress; per-service allow rules; only the egress proxy
  may reach `0.0.0.0/0` minus RFC1918/CGNAT/link-local/multicast. Well constructed.
- **KEDA** scales workers 1→10 and egress proxies 1→4 on `lookup.due_job_count(250)` via a
  dedicated `webhook_scaler` role that RLS otherwise blinds.
- **Release overlay:** images by digest, placeholders that render invalid until `release.yml` fills
  them, and a Sigstore `ClusterImagePolicy` (enforce) trusting only `release.yml` signatures on
  `main`/`v*`.
- **Open risks:** (1) pods may resolve public names via kube-dns → DNS-exfil channel (ADR-0037
  **proposed, no code**); (2) `images (backup)` not a required branch-protection check and a `v*`
  tag can point at any commit (restrict tag creation — authors note this); (3) all cluster evidence
  (bring-up, KEDA, admission, restore) is the authors' own trials, not reproduced here. **P2-03**
  (readiness ignores a hung DB) applies to the worker/API probes too.

## OpenTofu / IaC (score 78, confidence Low)

- **State encryption** (PBKDF2 + AES-GCM) with passphrase only via `TF_VAR_state_passphrase`, scripts
  refuse to run without ≥16 chars. Per-service internal CA and one cert each generated in state; the
  CA private key stays in state and is never sent to the cluster. Secrets (DB passwords, cursor key,
  master key) generated once and kept in state.
- **Risks:** the state holds *every* secret and the CA key — losing it or its passphrase is
  catastrophic (documented). The plain→encrypted state **migration fallback is still enabled and
  untested** (`versions.tf` TEMPORARY block); until removed, a misconfiguration could write plain
  text. Providers are HashiCorp (`hashicorp/kubernetes|helm|random|tls`) under OpenTofu — fine, but
  pin/lock discipline depends on `.terraform.lock.hcl` (present). No remote state/locking (local
  backend) — acceptable for single-operator, risky for teams.
- `k8s-up.ps1` runs OpenTofu in Docker (Smart App Control blocks `tofu.exe`); `k8s-up.sh` routes
  through WSL. These Windows-specific paths are the authors' documented workarounds.

## Backups infra

`infra/backup` (shared by Compose and the K8s CronJob): `pg_dump --format=custom` as the RLS-exempt
`webhook_backup` role, age-encrypted as written (no plaintext on disk), copied offsite, newest 7
kept, failed run retried hourly, refuses to run without an age recipient and an `.offsite` marker.
Solid mechanics; the gap is operational (DR not drilled for real — see PERFORMANCE-RELIABILITY).

## Drift Compose ↔ K8s

Consistent by design (same images, same role model, same mTLS). Differences are documented: K8s and
split omit email/tracing/OpenBao/Prometheus/Kafka/S3 in places; Compose lacks mTLS and admission.
No surprising drift found.
