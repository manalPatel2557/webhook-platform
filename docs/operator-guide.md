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

- `pg_dump --format=custom` of the whole database, as the owner role;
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

## 3. Audit checkpoints (DR-13): not in V1.0

DR-13 asks for the latest hash of each tenant's audit chain to be exported daily with the
backup. The hash chain itself (FR-OPS-01) arrives in **V1.1**; V1.0 has none, so there is no
hash to export and the backup exports none (decision recorded 2026-12-14; see `LEARNING.md`).

What V1.0 does have: `audit_events` is append-only for the application roles: `webhook_app`
and `webhook_worker` may only insert (and the API read), never update or delete. That does
not bind the owner role or a database superuser. **A database superuser can change or delete
audit entries without leaving a trace in V1.0.** The daily backups keep earlier copies of the
table for seven days, which is the only way to notice such a change.

From V1.1, the backup will also export each tenant's chain head. A superuser will then still
be able to rewrite a chain between two daily checkpoints, but not without the change showing
against the exported heads (risk R2).

## 4. Public demo through the tunnel

`docker compose --profile tunnel up -d` starts `cloudflared`, which dials out to Cloudflare and
prints a random `https://*.trycloudflare.com` address in its log
(`docker compose logs tunnel`). No port on this machine is opened. The address changes on every
restart.

**Before you start it, know what it exposes.** V1.0 has open registration and no rate limits
(FR-OPS-05 is V1.1). Anyone who finds the address can register, create endpoints pointing at any
public HTTPS host and use the worker to send signed requests there, up to 50 endpoints per
application. Run the tunnel only for a short demo, with known people, and stop it afterwards
(`docker compose stop tunnel`). Never start it with `WEBHOOK_DEV_MODE=true` (plain-HTTP endpoints)
or together with the benchmark overlay (`tools/load-tests/compose.bench.yml`).
