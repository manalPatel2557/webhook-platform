# ADR-0038: OpenBao in the split stack

Status: Proposed (18 December 2026). Requirements: FR-SEC-06, NFR-SEC-04, NFR-SEC-08, DR-14. No code has changed.

## Context and problem

OpenBao can hold the master key (ADR-0004), but only `docker-compose.yml` runs it, in development mode:

- plain HTTP, and the client (`security/key_provider/openbao.py`) has no CA or client certificate to use;
- in memory, so a restart loses the Transit key and with it every signing secret it wrapped;
- unsealed by itself, with a root token from `.env`.

ADR-0033 requires a client certificate on every connection in the split stack and does not mention OpenBao.
The stack therefore uses the local master-key file. This ADR proposes what has to be true before OpenBao replaces it.

## Decision proposed

| Part | Choice |
| --- | --- |
| TLS | TLS 1.3 only, client certificate required, from the internal CA |
| Storage | Integrated storage (Raft), one node, a volume of its own |
| Unsealing | By hand, Shamir shares |
| Access | One token per service, for two Transit operations only; never the root token |

### TLS

- `gen-mtls-certs.py` issues an `openbao` certificate into a `pki_openbao` volume. The listener sets
  `tls_min_version = "tls13"`, `tls_client_ca_file` to the internal CA and `tls_require_and_verify_client_cert = true`.
- The service joins `backend_net` only and publishes no port.
- The client gets the context of `client_ssl_from_env()`, as Valkey and the egress proxy do. With internal
  certificates set, an `http://` OpenBao URL stops start-up.
- The internal CA vouches for every service, so a certificate proves "one of ours", not which one. The
  token separates services; the network and certificate only keep others out.

### Storage

| Option | For | Against |
| --- | --- | --- |
| **Raft, one node (recommended)** | No other service; has a snapshot command | One copy: its backup matters |
| PostgreSQL | OpenBao's documentation calls it easier to run than Raft | A dump would then hold the wrapped secrets and the key store together, which DR-14 forbids. A second database server would avoid that, for more to run |
| In memory (today) | Nothing to keep | Every restart loses the key |

Snapshots go to another place than the database backups, and the shares to a third. A snapshot without
shares, or shares without a snapshot, opens nothing. A restore test covers both.

### Unsealing

| Option | For | Against |
| --- | --- | --- |
| **Shamir by hand (recommended)** | The key that opens the store is on no disk | Someone must unseal after every restart |
| Static seal (key in a file or variable) | Starts by itself | That file is worth as much as today's master-key file, so OpenBao would add little. Its documentation recommends it only where another trusted secret store exists |
| Transit seal (a second OpenBao) | Starts by itself | The second one needs unsealing too |
| Cloud KMS | Starts by itself | A paid account, against the project's zero-cost rule |

While it is sealed (FR-SEC-06): data keys stay cached for at most 5 minutes, then deliveries are deferred
without using up an attempt and the worker reports not ready. Ingestion goes on, except for what has to
wrap a new data key: encrypted payloads, new endpoints and rotated secrets.

### Access

- The operator initialises OpenBao once, by hand: enable Transit, create the key `webhooks`
  (not exportable, deletion not allowed), write the policy, make the tokens, revoke the root token.
  No script stores or prints the shares or the root token.
- The policy allows `update` on `transit/encrypt/webhooks` and `transit/decrypt/webhooks`, nothing else.
- Each of ingestion API, management API and worker has its own token, in a secret file. The client
  reads its token once and never renews it, so either it learns to renew a periodic token or the
  operator replaces tokens before they expire. An expired one gives a 4xx answer, which the client treats as a
  configuration error and **not** as an outage: deliveries would fail rather than be deferred. This has
  to be settled in code before OpenBao is used.
- OpenBao's audit log goes to its own volume.

## Changes needed if accepted

1. `openbao.py`, `key_provider/__init__.py`, `core/config.py`: TLS context, `https` rule, token renewal.
2. `gen-mtls-certs.py`, `docker-compose.split.yml` (an `openbao` profile) and its configuration file.
3. Operator guide: initialise, unseal, snapshot, restore, rotate, lost shares.
4. Tests: connection without a certificate refused; restart keeps the key; sealed means deferred, not
   failed; a token cannot read or export the key; snapshot and restore.

Secrets wrapped by the local key stay readable while `WEBHOOK_MASTER_KEY_FILE` is set. Nothing re-wraps
them, so that file can be retired only after every secret was rotated, or after a re-wrap command exists.

## Consequences

- The master key leaves the application containers, and a stolen database plus a stolen application
  disk no longer opens the secrets. A compromised worker can still ask for decryption while it runs.
- A restart of the machine needs a person before deliveries resume. For a laptop without one, the local
  key file remains the better choice, and stays the default.
- Losing the shares or the storage without a snapshot loses every signing secret (the procedure of DR-14).

## To decide and to check

- **Author's decisions:** manual unsealing or automatic start; number of shares and threshold (for example
  2 of 3); token renewal in the client or replacement by hand.
- **Check before building:** the documentation read was that of OpenBao 2.7; the pinned image is 2.4.1.
  Confirm there the listener options, the static seal, running one Raft node, the user the image runs
  as (it needs to own the certificate), and whether a health check passes while a client certificate is required.
