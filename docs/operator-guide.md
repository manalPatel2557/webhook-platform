# Operator guide: backups, key recovery, audit checkpoints

For whoever runs webhook-platform V1.0. Covers DR-11 (backups), DR-14 (master key) and DR-13
(audit checkpoints). Commands run from the repository root, with `.env` filled in from
`.env.example`. Design reference: `docs/sdlc/SDLC-record.md` C.5.8.

There are three separate things to keep safe, and each is stored apart from the others:

| What | Where it lives | Without it |
| --- | --- | --- |
| Database backups (encrypted) | `backups` volume and `BACKUP_OFFSITE_DIR` | Data since the last backup is lost |
| age private key (decrypts the backups) | Offline: password manager, printed copy, or a USB key in a safe | Every backup is unreadable |
| Master key file (`WEBHOOK_MASTER_KEY_FILE`) | Its own backup, never next to the database backups | Every stored signing secret is unrecoverable (DR-14) |

## 1. Database backups (DR-11)

**Targets:** one backup a day (RPO 24 hours), restore within 1 hour (RTO), the newest 7 kept.

### Set up once

1. Create an age key pair **on another, trusted machine** with a local install of
   [age](https://age-encryption.org) (not on this server, and not in a container here: Docker
   would log the private key to this server's disk):

   ```
   age-keygen -o age-identity.txt
   ```

   It prints the public key (`age1...`). Store `age-identity.txt` offline (see the table above);
   put only the public key in `.env`.
2. Mount **physically separate storage**: an external drive, or a folder shared from another
   machine. Another partition or another disk of this machine does not count (DR-11).
3. In `.env`:

   ```
   BACKUP_AGE_RECIPIENT=age1...        # the public key
   BACKUP_OFFSITE_DIR=/mnt/backup-drive/webhooks
   ```

   On Linux the folder must be writable by UID 70 (the `postgres` user of the backup image).
   Create an empty file named `.offsite` in it, **on the separate storage itself**: if the drive
   is ever not mounted, the folder underneath has no `.offsite` and backups stop with an error
   instead of quietly landing on this machine.
4. Start the backup service:

   ```
   docker compose --profile backup up -d
   ```

### What it does

The `backup` service (`infra/backup/backup.sh`) runs once at start, then every 24 hours:

- `pg_dump --format=custom` of the whole database; the owner role signs in and switches to
  `webhook_backup`, the read-only role that row-level security does not filter (ADR-0032);
- encrypted with `age` to `BACKUP_AGE_RECIPIENT` as it is written: no unencrypted dump ever
  touches disk;
- written to the `backups` volume, then copied to `BACKUP_OFFSITE_DIR`, as
  `webhooks-<UTC time>.dump.age`;
- in both places, everything but the newest 7 files is deleted.

A failed run is retried after an hour; its partial `.part` file is removed at once, or at the
start of the next run if the container was killed. The service refuses to run if
`BACKUP_AGE_RECIPIENT` or `BACKUP_OFFSITE_DIR` is not set, or if `.offsite` is missing. Check it with
`docker compose logs backup`: each success prints `backup written: <name> (<bytes> bytes)`.

The backups contain everything in the database, including password hashes, API key hashes and
the signing secrets in their encrypted form; they are only as safe as the age private key.

### Restore

`infra/backup/restore.sh <file> <database>` decrypts one backup and restores it into a **new**
database; it fails rather than touch a database that already exists. If decryption or the
restore fails, it drops the database it created, so the command can simply be run again. Mount the age private
key only for the restore:

```
docker compose --profile backup run --rm --no-deps \
  -v /path/to/age-identity.txt:/run/age-identity:ro -e BACKUP_AGE_IDENTITY_FILE=/run/age-identity \
  backup sh /backup/restore.sh /backups/offsite/webhooks-<time>.dump.age webhooks_restore
```

To check the restored copy, open every signing secret in it with the master key (this prints
IDs only, never secret material):

```
RESTORE_DB=webhooks_restore docker compose --profile restore run --rm --no-deps restore-check
```

It exits 0 only if at least one secret opened and none failed. Drop the copy afterwards:
`docker compose --profile backup run --rm --no-deps backup dropdb webhooks_restore`.

**Recovering onto a new server** (the database is lost): install the repository, restore `.env`
and the master key file (section 2), then:

1. `docker compose up -d postgres` (an empty volume runs `infra/postgres/init-roles.sh`, which
   creates the login roles the backup's grants refer to);
2. drop the empty database it created, so the restore can create it. The command refuses if
   the database has any table, so it cannot delete a database that was not lost:

   ```
   docker compose --profile backup run --rm --no-deps backup sh -c \
     '[ "$(psql -tAc "SELECT count(*) FROM pg_tables WHERE schemaname = current_schema()")" = 0 ] && dropdb webhooks'
   ```

3. restore the newest backup into `webhooks` with the restore command above;
4. `docker compose up -d`, then run `restore-check` with `RESTORE_DB=webhooks`.

Messages accepted after the backup was taken are lost; senders that retry with the same
`Idempotency-Key` are accepted again.

### Upgrading an older volume (bootstrap role, ADR-0032)

PostgreSQL's first role is a superuser for good. Volumes made before 18 December 2026 have
`webhook_owner` as that role. They still start and migrate, but the owner stays a superuser. To get
the plain owner, move the data to a new volume; the old one is kept.

In `.env`, set `WEBHOOK_OWNER_PASSWORD` to the **old** `POSTGRES_PASSWORD`, and give
`POSTGRES_PASSWORD` a new value (`POSTGRES_USER` is no longer read). Then:

1. Stop the writers, start PostgreSQL on the old volume and add the missing `webhook_backup` role.
   Backups of an old volume fail until this is done, even if you don't move the data:

   ```
   docker compose stop api worker partitions
   docker compose up -d postgres
   docker compose exec -e POSTGRES_USER=webhook_owner postgres sh /docker-entrypoint-initdb.d/init-roles.sh
   ```

2. Take a backup, then stop the old stack. `down` without `-v` keeps its volumes:

   ```
   docker compose --profile backup run --rm --no-deps backup sh /backup/backup.sh
   docker compose --profile backup down
   ```

3. Start a stack with a new name, and so a new volume, and follow "Recovering onto a new server"
   above with that name in every command (`docker compose -p webhooks2 ...`). Restore from
   `BACKUP_OFFSITE_DIR`: the local `backups` volume belongs to the old name.
4. Check it: this must print `f`.

   ```
   docker compose -p webhooks2 exec postgres psql -U webhook_bootstrap -d webhooks -tAc "SELECT rolsuper FROM pg_roles WHERE rolname = 'webhook_owner'"
   ```

Keep the old volume until `restore-check` passes on the new stack.

### Restore test before each release (DR-11, C.5.8)

A release is blocked until both pass:

1. **Pipeline test**, automated: with the stack running and at least one endpoint created,

   ```
   sh infra/backup/restore-test.sh
   ```

   It takes a fresh backup with a throwaway age key, checks that retention keeps 7, that the
   off-site copy is identical and that the file is encrypted, restores into a new database,
   runs `restore-check` there, and drops it. It ends with `PASS restore test`.
2. **Real restore**, by hand: restore the newest file from `BACKUP_OFFSITE_DIR` with the
   **offline** age private key, and run `restore-check` against it with the **backed-up copy**
   of the master key (`WEBHOOK_MASTER_KEY_FILE=/path/to/recovered/key` before the command).
   This is what proves the keys you stored can actually recover the data. Write down how long
   it took: it must stay under the 1-hour RTO.

## 2. Master key (DR-14)

The master key file (`WEBHOOK_MASTER_KEY_FILE`, 32 random bytes in Base64) wraps the data key
of every endpoint signing secret (envelope encryption, ADR 0004). It is never in the database,
so it is never in a database backup.

**Back it up separately**, right after creating it and whenever it is replaced: a password
manager entry or a printed copy, kept apart from the database backups and from the age private
key. Never put it in `BACKUP_OFFSITE_DIR`. The release restore test above uses this copy.

### If the master key is lost

Stored signing secrets cannot be recovered: there is no other copy of the key that wrapped
them, by design. Every endpoint secret must be replaced, and every receiver must be given the
new one. V1.0 has no secret-rotation route (FR-SEC-02 arrives in V1.1), so replace endpoints:

1. Create a new master key and point `WEBHOOK_MASTER_KEY_FILE` at it:
   `python -c "import os, base64; print(base64.b64encode(os.urandom(32)).decode())" > master.key`.
   Back it up separately at once.
2. `docker compose up -d` to restart the api and worker with the new key.
3. For every tenant and application, for every endpoint:
   1. `POST /v1/apps/{app}/endpoints` with the same `url`, `filters` and `description`: the new endpoint gets a
      new secret, sealed with the new key;
   2. `GET /v1/apps/{app}/endpoints/{new id}/secret` and give the secret to the receiver;
   3. `DELETE /v1/apps/{app}/endpoints/{old id}`.
4. After the worker's next hourly maintenance run (it removes deleted endpoints and their
   secrets once no job is in flight), run `restore-check` with `RESTORE_DB=webhooks`: any
   endpoint it still lists has a secret from the lost key.

Until an endpoint is replaced, its deliveries cannot be signed and will not succeed. Messages
sent before the replacement are not delivered to the new endpoint, and replay cannot help: it
targets only the endpoints that originally got the message. Ask senders to send those messages
again.

## 3. Audit checkpoints (DR-13)

From V1.1 every tenant's audit events form a hash chain (FR-OPS-01): each event stores the
hash of the one before it, and `audit_chain_heads` holds the newest hash per tenant. Each
backup run also writes `webhooks-<time>.audit-chain.tsv` (tenant, hex hash, time) beside the
dump, locally and on the separate storage, and keeps the newest seven.

**A database superuser can still rewrite a chain between two daily checkpoints** (risk R2): the
chain proves order and completeness only against a checkpoint taken before the change. To check,
run `python -m webhooks.cli.admin verify-audit` (FR-OPS-02, owner role): it recomputes every
tenant's chain, prints the first altered event (or that events are missing from the end) and
exits 1 if any chain is broken; then compare each checkpoint's exported hash with the chain.
Events written in V1.0 have no hashes; the chain starts with the first V1.1 event.

The export reads `audit_chain_heads` as the owner role, which bypasses row-level security only
while it is a superuser (the local image). Before making the owner a plain role, give the export
a lookup function.

## 4. Public demo through the tunnel

`docker compose --profile tunnel up -d` starts `cloudflared`, which dials out to Cloudflare and
prints a random `https://*.trycloudflare.com` address in its log
(`docker compose logs tunnel`). No port on this machine is opened. The address changes on every
restart.

**Before you start it, know what it exposes.** Registration is open. From V1.1, requests are
rate-limited per IP and per credential (FR-OPS-05; sign-in and registration 20 a minute per IP),
which slows abuse but does not stop it. Anyone who finds the address can register, create endpoints pointing at any
public HTTPS host and use the worker to send signed requests there, up to 50 endpoints per
application. Run the tunnel only for a short demo, with known people, and stop it afterwards
(`docker compose stop tunnel`). Never start it with `WEBHOOK_DEV_MODE=true` (plain-HTTP endpoints)
or together with the benchmark overlay (`tools/load-tests/compose.bench.yml`).

## 5. V1.1 services

| Service | What to set | Notes |
| --- | --- | --- |
| Valkey (`valkey`) | nothing; the api reads `WEBHOOK_VALKEY_URL` | Rate-limit counters only, no volume. If it is down, requests are let through and a warning is logged (CR-15). Limits: `WEBHOOK_RATE_*_PER_MIN` in `.env` |
| Mailpit (`mailpit`) | `WEBHOOK_SMTP_*` for a real server | Failure notices to owners and admins (FR-END-06), at most one per endpoint per hour. Development mail is at http://127.0.0.1:8025 |
| OpenBao (`--profile openbao`) | `WEBHOOK_KEY_PROVIDER=openbao`, `WEBHOOK_OPENBAO_URL`, token file `WEBHOOK_OPENBAO_TOKEN_FILE` | The compose service is development mode (in memory, lost on restart). Enable the Transit engine and create the `webhooks` key once (commands in `.env.example`). Keep `WEBHOOK_MASTER_KEY_FILE` set so secrets wrapped by the local key stay readable. Unwrapped data keys are cached for 5 minutes |
| Prometheus and Grafana (`--profile observability`) | `GRAFANA_ADMIN_PASSWORD` | Grafana on http://127.0.0.1:3001 with the "Webhook platform" dashboard. `/metrics` is never reachable through Caddy |
| Dashboard (`dashboard`) | nothing | Served through Caddy at http://127.0.0.1:8000/. The customer portal is `/portal/`, reached only through a portal link |

**Portal links** are bearer capabilities: whoever holds one within its 10 minutes gets a
60-minute session for that application. Send a link only to the intended customer, over a
channel you trust. `DELETE /v1/apps/{app}/portal-sessions` (or "End all portal sessions" in the
dashboard) ends every session and unused link of the application at once.

## 6. Operator settings after V1.1

- **Endpoint quota (FR-END-07):** each application may have 50 endpoints; change it with
  `python -m webhooks.cli.admin set-endpoint-quota TENANT_ID APP_ID QUOTA` (1-1000).
- **Failing endpoints (FR-END-05):** the hourly maintenance pass disables an endpoint with no
  success for 5 days and a failed attempt in the last day (`disabled_reason = failing`) and
  emails the owners and admins. Re-enabling it is the tenant's choice.
- **Worker bounds (FR-DEL-10):** a worker holds at most 100 sends and 16 MiB of bodies in
  flight (`worker/dispatcher.py`).
- **Configuration check (FR-OPS-06):** the API, worker and admin commands exit at start with
  one line per missing or invalid `WEBHOOK_*` setting; values are never printed.
- **Passkeys (FR-AUTH-02):** need `WEBHOOK_PUBLIC_URL` to be the address users open the
  dashboard at (its host name is the WebAuthn RP ID; browsers allow `localhost` without HTTPS).

## 7. Split stack (ADR-0029, ADR-0033)

`docker compose -f docker-compose.split.yml up -d --build` runs the APIs, worker and egress proxy
as separate services, with mutual TLS between all of them. It reads the same `.env`.

- **Certificates:** the `certs` service issues them into volumes on the first `up`. There is
  nothing to create by hand, and a `certs/` folder from an earlier version is no longer read.
- **Renewal:** certificates last a year. Any `up` in the last 30 days replaces them; then run
  `docker compose -f docker-compose.split.yml restart`, because services read them at start.
- **New CA** (a leaked key): stop the stack with `down` (without `-v`, which would delete the
  database too), remove the volumes whose names contain `pki_` with `docker volume rm`, and start again.
- **Check:** `sh scripts/split-smoke.sh` tests a throwaway copy on port 18000 and removes it.
- **S3:** destinations and the archive work; the worker signs and the egress proxy sends (ADR-0035).
- **Kafka as the job queue:** set `WEBHOOK_QUEUE_BACKEND=kafka` and add `--profile kafka`.
- **Backups:** `docker compose -f docker-compose.split.yml --profile backup up -d`, with the settings of
  section 1. Give this stack a `BACKUP_OFFSITE_DIR` of its own: two stacks in one folder would delete each
  other's backups. `restore-test.sh` and `restore-check` work on the main stack only.
- **Not supported here:** Kafka destinations (refused at start), failure notices by email, tracing and
  OpenBao (proposed in [ADR-0038](adr/0038-openbao-in-the-split-stack.md)).

## 8. Kafka, S3 archive and post-quantum TLS (ADR-0035)

- **Kafka queue:** `WEBHOOK_QUEUE_BACKEND=kafka` with `--profile kafka`. If Kafka is away, jobs stay in
  `job_outbox` and the worker delivers from PostgreSQL; pointers are published when it is back.
- **S3 archive (FR-OPS-09):** set `WEBHOOK_ARCHIVE_S3_*`. Messages past retention are deleted only once
  the store has their archive. A store with a private address needs
  `WEBHOOK_ARCHIVE_S3_ALLOW_PRIVATE=true`; where internal certificates are set, a private HTTPS
  store needs one from the same CA.
- **Post-quantum TLS:** `--profile pq-tls` serves `https://127.0.0.1:8443` with a certificate of
  Caddy's own CA, so clients warn until they trust it.
- **Checks:** `sh scripts/live-infra.sh` and `sh scripts/pq-smoke.sh`, each on throwaway containers.

## 9. Kubernetes (ADR-0030, ADR-0034)

`sh scripts/k8s-up.sh` (or `scripts/k8s-up.ps1`) goes from nothing to a running k3d cluster, and
deploys the current checkout when run again. It needs docker, k3d and kubectl, and the
shell script OpenTofu too (the PowerShell one runs it in Docker). It uses its own kubeconfig file and
leaves your current context alone.

- **Keep `infra/terraform/terraform.tfstate` like the master key.** It holds every password, the
  master key and the CA's key, encrypted with a passphrase you supply (below). If it is lost, the
  next run makes new ones and the stored signing secrets cannot be opened.
- **Restoring a backup made under another master key:** set `TF_VAR_master_key` to it first.
- **Certificates** last a year; a run in the last 30 days renews them and restarts the application
  pods. Restart `postgres` and `valkey` yourself then: `kubectl -n webhook-platform rollout restart
  statefulset/postgres deployment/valkey`.
- **Not in the cluster:** email, tracing, Prometheus, Kafka and S3.
- **Check:** `KUBECONFIG=... sh scripts/k8s-smoke.sh`, on a test cluster only: it adds a tenant and
  30,000 jobs.

### The OpenTofu state and its passphrase

The state is encrypted (PBKDF2, AES-GCM). `TF_VAR_state_passphrase` is the only way to supply the
passphrase: 16 characters or more, for example from `openssl rand -base64 32`. Both scripts stop before
they create anything if it is missing or too short. Plain Terraform cannot read this state; use
OpenTofu 1.8 or later. To enter it without leaving it in the shell history (bash):

```
read -rs TF_VAR_state_passphrase && export TF_VAR_state_passphrase
```

- **Keep the passphrase** in a password manager, like the master key, and apart from the state file.
- **Lost passphrase, lost state:** nothing can recover it. The next run would need a new state, with a
  new master key and new passwords. While the cluster still runs, first save the master key from it
  (`kubectl -n webhook-platform get secret webhook-secrets -o jsonpath='{.data.master_key}' | base64 -d`)
  and take a database backup.
- **Missing or wrong passphrase:** `tofu` stops with an error and changes nothing. Supply the right one; do not
  delete the state.
- **Lost state file:** put back your copy of `terraform.tfstate` and use the passphrase it was written with.
- **A state from before encryption** is still read, and encrypted when it is next written. Check with
  `grep -c encrypted_data infra/terraform/terraform.tfstate`: `0` means it is still plain text; run
  `tofu -chdir=infra/terraform apply -refresh-only` and check again. Then remove the temporary fallback in
  `versions.tf` as its comment says, and delete plain-text copies, `terraform.tfstate.backup` included.
- **Rotation:** in `versions.tf` add a key provider and a method named `v2`, fed by a new variable
  `state_passphrase_v2`. Make `v2` the method of `state` and `plan`, and `method.aes_gcm.v1` the
  `fallback` of `state`. Run an apply with both variables set, check that the state opens, then remove
  `v1`. Never rename an existing key provider: its name is stored with the state.

### Backups in the cluster (DR-11)

The `backup` CronJob runs the Compose stack's `backup.sh` daily at 02:00 UTC: encrypted, the newest
seven kept, a failed run retried after an hour. Until these steps are done it fails and says why:

1. Set `TF_VAR_backup_age_recipient` to your age public key for every `k8s-up` run. Without it the
   next run empties the value again.
2. In `infra/k8s/base/backup.yaml`, replace the placeholder sizes, and give `backup-offsite` a storage
   class on **physically separate storage**. In k3d both volumes are on this machine's disk: that tests
   the job, and is no off-site copy.
3. Create the marker file on that volume, once:

   ```
   kubectl apply -f - <<'YAML'
   apiVersion: v1
   kind: Pod
   metadata: {name: offsite-marker, namespace: webhook-platform}
   spec:
     restartPolicy: Never
     automountServiceAccountToken: false
     securityContext: {runAsUser: 70, runAsGroup: 70, fsGroup: 70, runAsNonRoot: true, seccompProfile: {type: RuntimeDefault}}
     containers:
       - name: marker
         image: webhook-platform/backup:local
         imagePullPolicy: Never
         command: ["touch", "/backups/offsite/.offsite"]
         securityContext: {allowPrivilegeEscalation: false, capabilities: {drop: ["ALL"]}}
         volumeMounts: [{name: offsite, mountPath: /backups/offsite}]
     volumes: [{name: offsite, persistentVolumeClaim: {claimName: backup-offsite}}]
   YAML
   ```

   When it has completed, delete it: `kubectl -n webhook-platform delete pod offsite-marker`.
4. Run one now: `kubectl -n webhook-platform create job --from=cronjob/backup backup-now`.

Such a manual job is not covered by `concurrencyPolicy`: do not start one while a scheduled run is active.

### Restoring in the cluster (DR-11, DR-14)

The backup is restored into a new database, checked there, and only then put in the place of `webhooks`,
which is renamed and kept. The applications are down from step 2 to step 6. Messages accepted after the
backup are lost, as in section 1.

You need the backup file, the age private key and the master key the backup was made under. Run the
commands from the repository root, in one shell.

**1. The cluster.** If it still runs, go on. If it is lost, make a new one first: set `TF_VAR_master_key` to
the saved master key, as you set the state's passphrase above, then run `k8s-up`. Keep `TF_VAR_master_key` set
for **every** later run of that cluster: without it `k8s-up` puts a newly generated key in its place, and the
stored signing secrets no longer open. Then name your files:

```sh
export KUBECONFIG=/path/to/kubeconfig      # k8s-up prints it
export MSYS_NO_PATHCONV=1                  # for Git Bash on Windows; harmless elsewhere
k="kubectl -n webhook-platform"
BACKUP_DIR=/path/to/folder                 # where the backup file is
DUMP=webhooks-<time>.dump.age
AGE_KEY=/path/to/age-identity.txt
```

**2. Stop the applications, the autoscalers and the scheduled backup.** No backup job may be running.

```sh
$k patch cronjob backup -p '{"spec":{"suspend":true}}'
$k delete scaledobject --all
$k scale deployment -l tier=app --replicas=0
$k wait --for=delete pod -l 'app in (worker,ingestion-api,management-api,partitions)' --timeout=120s
```

**3. Start the restore pod and copy the backup in.** Skip the `cp` if the file is already on the `backup-offsite`
volume. The two checksums must be equal. Use `kubectl cp`: `kubectl exec -i ... cat` was seen to cut files short.

```sh
$k create secret generic restore-age --from-file=identity="$AGE_KEY"
$k apply -f infra/k8s/restore.yaml -l step=restore
$k wait --for=condition=Ready pod/restore --timeout=120s
(cd "$BACKUP_DIR" && $k cp "$DUMP" "restore:/backups/offsite/$DUMP" && sha256sum "$DUMP")
$k exec restore -- sha256sum "/backups/offsite/$DUMP"
```

**4. Restore and check.** The check must print `failed: 0` and at least one secret opened. If it fails, stop
here: the master key is the wrong one, and `webhooks` has not been touched.

```sh
$k exec restore -- sh /backup/restore.sh "/backups/offsite/$DUMP" webhooks_restore
$k delete job restore-check --ignore-not-found
$k apply -f infra/k8s/restore.yaml -l step=check
$k wait --for=condition=complete job/restore-check --timeout=120s
$k logs job/restore-check
```

**5. Swap the databases.** If this reports that `webhooks` is being accessed by other users, something from
step 2 still runs.

```sh
$k exec restore -- psql -d postgres -v ON_ERROR_STOP=1 --single-transaction \
  -c 'ALTER DATABASE webhooks RENAME TO webhooks_before_restore' \
  -c 'ALTER DATABASE webhooks_restore RENAME TO webhooks'
```

**6. Start everything again.** Run `k8s-up` with the same `TF_VAR_*` values as before. It also migrates a
backup made by an older version. Then:

```sh
$k patch cronjob backup -p '{"spec":{"suspend":false}}'
$k wait --for=condition=Ready scaledobject --all --timeout=120s
$k get deployment
```

Sign in, open an endpoint and send it a test message. On a new cluster also do step 3 of "Backups in the cluster".

**7. Clean up.** The first command deletes the replaced database for good: run it only when you are sure of
the restored one. The others remove the age private key from the cluster; do not leave it there.

```sh
$k exec restore -- dropdb webhooks_before_restore
$k delete pod/restore job/restore-check secret/restore-age
```

With the release overlay, use the image references from its `release.yaml` in `infra/k8s/restore.yaml`, leave out
`imagePullPolicy`, and in step 6 deploy the overlay instead of running `k8s-up`.

### Release images (NFR-SEC-11)

`infra/k8s/overlays/release` runs the signed GHCR images by digest, and the cluster refuses unsigned
ones. Set-up and order of deployment: [ADR-0036](adr/0036-signed-image-admission.md) (proposed;
tried on k3d on 19 December 2026). The backup image is
published and signed too. For the marker pod above, use its reference from `release.yaml` and leave out
`imagePullPolicy`.

## 10. Production deployment

V2 is not released and not declared ready for production: read the open gates in the
[tracker](V2-IMPLEMENTATION-TRACKER.md#open-gates-and-known-limits) first. This section puts the steps in
order and links to the sections above for the details. No real deployment exists yet, so nothing here has been tried
as a whole.

### Before you start

- A Linux host with Docker and Compose for `docker-compose.yml`, or a cluster (section 9). Two of the
  split stack's limits matter here: no failure notices by email, and no OpenBao (section 7).
- A domain, and something that ends TLS for it (below).
- An SMTP server: set `WEBHOOK_SMTP_*`. The default, Mailpit, only catches mail for development.
- Storage on another machine or an external drive for backups, and a password manager for the keys.
- `.env` from `.env.example`, with every `change-me` value replaced and `WEBHOOK_DEV_MODE=false`. Set
  `WEBHOOK_PUBLIC_URL` to the `https://` address users open: portal links and passkeys depend on it.

### Keys to create and back up

Keep each one apart from the database backups and from the others.

| Key | Create it | If it is lost |
| --- | --- | --- |
| Master key (`master.key`) | The `python -c` command in `.env.example`; on Kubernetes OpenTofu makes it | Every signing secret must be replaced (section 2) |
| age private key | `age-keygen`, on another machine (section 1) | No backup can be read |
| OpenTofu passphrase and `terraform.tfstate`, Kubernetes only | `openssl rand -base64 32` (section 9) | New passwords and a new master key, unless you saved the old one |

### TLS and the domain

Caddy does **not** get a certificate for your domain. In `infra/caddy/Caddyfile` it listens on plain HTTP with
`auto_https off`, and Compose publishes it on `127.0.0.1:8000` only. TLS must end in front of it. The
bundled `--profile tunnel` is a demo: its address is random and changes on every restart (section 4).

Whatever ends TLS for your domain must:

- forward to `127.0.0.1:8000`, and leave no other way in: PostgreSQL, Mailpit, Grafana, Jaeger, Kafka and the
  S3 store are published on localhost only; keep them there;
- **set `CF-Connecting-IP` to the client's address, replacing any value the client sent.** Caddy trusts this
  header from private addresses. Without it, every client shares one per-IP rate limit; passed
  through unchanged, a client can choose its own address. Cloudflare sets it.

Caddy already sends `Strict-Transport-Security` for a year, subdomains included, so be sure that HTTPS works on them all.
Sign-in cookies are `Secure`: the dashboard needs HTTPS at any address other than localhost.

### OpenBao

The OpenBao service in `docker-compose.yml` runs in **development mode**: plain HTTP, in memory, unsealed by itself with
a root token from `.env`. A restart loses the key, and with it every secret it wrapped. Do not use it in
production. Use the master key file (`WEBHOOK_KEY_PROVIDER=local`). What a production OpenBao would need is
proposed, not built, in [ADR-0038](adr/0038-openbao-in-the-split-stack.md).

### Off-site backups and the restore drill

1. Set up section 1 and wait for `backup written:` in `docker compose logs backup`.
2. Run the drill before going live and before each release: both parts of "Restore test before each
   release" in section 1. The second part is the one that counts here: the newest **off-site** file, the
   **offline** age key and the **backed-up copy** of the master key.
3. Write down the date and how long it took (target: 1 hour). This real-keys restore has not been done yet
   ([release checklist](release-checklist.md)).

On Kubernetes follow "Backups in the cluster" in section 9. Restores from a cluster and
a split-stack backup passed once, with little data: see "Restore test" in the
[tracker](V2-IMPLEMENTATION-TRACKER.md). For the cluster follow
"Restoring in the cluster" in section 9.

### What to watch

`--profile observability` runs Prometheus and a Grafana dashboard for the main stack. **No alert rules and no
alert manager are included:** add your own. The worker and API export these metrics:

| Watch | Metric | Alert when |
| --- | --- | --- |
| Processes | `up` (Prometheus' own) | A target is down |
| Delivery lag | `webhooks_delivery_lag_seconds` | p95 stays above 1 s, the NFR-PERF-03 target for healthy endpoints. Retries count too, so slow or failing endpoints raise it |
| Queue | `webhooks_queue_jobs{status}` | `pending` keeps growing: too few workers, or none |
| Failures | `webhooks_delivery_attempts_total{result,error_class}` | The share of `failure` jumps. `key_unavailable` should always be 0: the key that wrapped a secret is not loaded |
| Endpoints | `webhooks_endpoint_breakers{state}` | `open` jumps: many receivers fail at once, so suspect your own network first |
| Receivers | `webhooks_delivery_attempt_seconds` | For diagnosis: slow receivers hold send slots |
| API | `webhooks_http_requests_total{route,status}`, `webhooks_http_request_seconds{route}` | 5xx answers, or a rising p95 |

Not in any metric, so check them another way:

- **Refused requests.** The 503 of `WEBHOOK_MAX_IN_FLIGHT_REQUESTS` and the 429 of the rate limits are answered
  before the request is counted. The first logs `too many requests in flight; request refused`.
- **Backups:** the age of the newest file in `BACKUP_OFFSITE_DIR`.
- **Readiness:** `/readyz` through Caddy names the dependency that is missing.
- **Disk space**, and the **one-year certificates** of the split stack and the cluster (sections 7 and 9).
- **Audit chain:** `verify-audit` (section 3).

### Upgrade and rollback

1. Read the changes, then take a backup: `docker compose --profile backup run --rm --no-deps backup sh /backup/backup.sh`.
2. Check out the new tag and run `docker compose up -d --build`. The `migrate` service runs
   `alembic upgrade head` and exits; the API, worker and partition service start only if it succeeded.
   Expect a short interruption. Jobs stay in PostgreSQL and go on afterwards.
3. Check `/readyz`, `docker compose ps` and the queue.

On Kubernetes, `scripts/k8s-up.sh` deploys the current checkout when it is run again.

**Migrations only go forward;** there is no downgrade.

- **The release has no new migration:** check out the previous tag and run step 2 again.
- **It has one:** older code on a newer schema is not tested, so prefer fixing forward. Otherwise stop the stack with
  `docker compose --profile backup down` (without `-v`, which would delete its volumes), check out the
  previous tag, and restore the backup of step 1 into a stack with a new name, as in step 3 of "Upgrading an older volume" (section 1).
  Everything accepted after that backup is lost.

### Release process

1. Complete [`docs/release-checklist.md`](release-checklist.md) on the release commit, restore drill included.
2. Tag it `v*` and push the tag. Restrict who may create such tags: the admission policy trusts
   images signed from them.
3. `release.yml` builds the backend, dashboard and backup images, pushes them to GHCR, attaches an SBOM, and signs and verifies
   them with cosign. Then it writes their digests into `infra/k8s/overlays/release` and uploads the
   result as the `release-manifests` artifact, kept for 30 days. Nothing is committed, so save the artifact.
4. Deploy from that artifact, in the order of [ADR-0036](adr/0036-signed-image-admission.md):
   policy-controller, `admission-policy.yaml`, then `release.yaml`. The cluster then refuses unsigned images under our names.

Compose builds its images locally and has no such check.

## 11. Supabase as the database host (ADR-0039)

Supabase runs PostgreSQL; everything else (auth, API keys, RLS, queue, migrations) stays ours. Only the
database is used, never Supabase Auth or its REST API. **Not yet tried against a real project:** do steps 1 to 4 on a
test project first and record what happened in ADR-0039.

### 1. Create the project

In the Supabase dashboard, create a project in the region the data may live in, and note:

- the project ref (the `abcd...` part of `https://abcd....supabase.co`);
- under **Connect**, the **Session pooler** host (`aws-0-<region>.pooler.supabase.com`, port 5432). Never the
  transaction pooler on 6543: it breaks the worker's advisory lock;
- the `postgres` password, kept in your password manager only;
- under **Database settings**, the SSL certificate: download it, for example to `secrets/supabase-ca.crt`.

### 2. Check what `postgres` may do, then create the database

Every command below runs `psql` in a throwaway container. Set these in the shell first (not in `.env`):

```sh
export PGHOST=aws-0-<region>.pooler.supabase.com PGPORT=5432 PGSSLMODE=verify-full PGSSLROOTCERT=/ca.crt
export PGUSER=postgres.<project-ref>
read -rs PGPASSWORD; export PGPASSWORD   # the postgres password; not kept in shell history
psql_sb() { docker run --rm -i -e PGHOST -e PGPORT -e PGSSLMODE -e PGSSLROOTCERT -e PGUSER -e PGPASSWORD \
  -v "$PWD/secrets/supabase-ca.crt:/ca.crt:ro" postgres:16 psql -v ON_ERROR_STOP=1 "$@"; }
```

Preflight: every column must be `t`. If one is `f`, stop: `init-roles.sh` would fail, and ADR-0039 needs a new decision.

```sh
psql_sb -d postgres -c "SELECT r.rolcreaterole, r.rolcreatedb, r.rolbypassrls,
  EXISTS (SELECT FROM pg_auth_members m WHERE m.roleid = 'pg_read_all_data'::regrole
          AND m.member = r.oid AND m.admin_option) AS can_grant_read_all
  FROM pg_roles r WHERE r.rolname = current_user"
psql_sb -d postgres -c "SELECT version()"   # CI tests PostgreSQL 16; note a newer major
psql_sb -d postgres -c "CREATE DATABASE webhooks"
```

### 3. Create the roles

`init-roles.sh` makes the same roles as the local stack (C.5.4) and hands the `webhooks` database to `webhook_owner`.
The three passwords come from `.env`; use long random ones without `@`, `:` or `/`, because they go into URLs.

```sh
set -a; . ./.env; set +a
docker run --rm -e PGHOST -e PGPORT -e PGSSLMODE -e PGSSLROOTCERT -e PGPASSWORD \
  -e POSTGRES_USER="$PGUSER" -e POSTGRES_DB=webhooks \
  -e WEBHOOK_OWNER_PASSWORD -e WEBHOOK_APP_PASSWORD -e WEBHOOK_WORKER_PASSWORD \
  -v "$PWD/secrets/supabase-ca.crt:/ca.crt:ro" -v "$PWD/infra/postgres/init-roles.sh:/init-roles.sh:ro" \
  postgres:16 sh /init-roles.sh
unset PGPASSWORD
```

Check that each role can sign in through the pooler (user names carry the project ref):

```sh
PGUSER=webhook_app.<project-ref> PGPASSWORD="$WEBHOOK_APP_PASSWORD" psql_sb -d webhooks -c "SELECT current_user"
```

### 4. Start the stack

Add to `.env`:

```sh
SUPABASE_PROJECT_REF=<project-ref>
SUPABASE_POOLER_HOST=aws-0-<region>.pooler.supabase.com
SUPABASE_DB=webhooks
SUPABASE_CA_FILE=./secrets/supabase-ca.crt
```

```sh
docker compose -f docker-compose.yml -f docker-compose.supabase.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.supabase.yml logs migrate   # must end without an error
```

Then check `/healthz` and `/readyz` as for the local stack.

### What changes for operators

- **Backups:** the `backup` and `restore-check` services do not start. Supabase's plan decides the backups (daily on
  paid plans, point-in-time recovery as an add-on; none to download on the free plan). The DR-11 restore drill restores
  a Supabase backup into a new project and runs `check-secrets` against it. The master key (section 2) is still yours to keep.
- **Connections:** the API and worker each open up to 10 connections per process. Keep the session pooler's pool size
  (project settings) above the total, or requests wait for a connection.
- **Free projects** pause after a week without use. Use a paid plan for anything with customers.
- **Going back** to the local database: `pg_dump` the `webhooks` database as `webhook_owner` (with `--role webhook_backup`),
  restore it as in section 1, and start without the override file.
