# Manual testing on the local stack

How to click through the platform by hand on one machine. Everything runs in Docker.

## 1. Start

```powershell
docker compose up -d --build
docker compose -f docker-compose.yml -f docker-compose.manual.yml up -d receiver receiver-tunnel
python scripts/manual-seed.py
```

The last line registers a fresh user and tenant, creates the event type `order.created`, an
application `Shop`, two endpoints and an API key, sends one message and waits for it to arrive.
The login, API key and IDs are in `secrets/manual-test.json` (git-ignored). Run it again for a
second, separate tenant (useful for checking tenant isolation).

Why the tunnel: endpoint URLs must be public (FR-END-02), so a receiver on the Docker network is
refused. `receiver-tunnel` gives it a random public `https://*.trycloudflare.com` address. The URL
changes each time the tunnel restarts; then rerun the seed script, or edit the endpoints.

| What | Where |
| --- | --- |
| Dashboard | http://127.0.0.1:8000 (log in with the email and password from the JSON file) |
| API | http://127.0.0.1:8000/v1 (OpenAPI: `backend/openapi.json`) |
| Received webhooks | http://127.0.0.1:9000/log |
| Emails (failure notices, invitations) | http://127.0.0.1:8025 (Mailpit) |
| Logs | `docker compose logs -f worker api` |

## 2. Receiver paths

Point an endpoint at `<tunnel URL>` plus one of these (`tools/chaos-receiver/receiver.py`):

| Path | Answer | Shows |
| --- | --- | --- |
| `/ok` | 200 | a normal delivery |
| `/flaky/50` | 500 half the time | retries with backoff |
| `/status/500` | always 500 | retries; the circuit breaker opens after 10 failures in a row (auto-disable needs 5 days, FR-END-05) |
| `/status/410` | 410 | endpoint disabled at once, notice email in Mailpit |
| `/retry-after/120` | 429 + Retry-After | throttling |
| `/slow/20` | 200 after 20 s | the 15 s timeout |
| `/redirect` | 302 to the metadata address | 3xx is never followed (FR-DEL-09) |

**Signatures:** copy an endpoint's `whsec_` secret from the dashboard, then
`$env:RECEIVER_SECRET="whsec_..."; docker compose -f docker-compose.yml -f docker-compose.manual.yml up -d receiver`.
New entries in `/log` then carry `"signature_valid": true`. (This restarts the receiver, not the
tunnel, so the URL stays.)

## 3. Send messages

```powershell
$c = Get-Content secrets/manual-test.json | ConvertFrom-Json
$h = @{ Authorization = "Bearer $($c.api_key)"; "Idempotency-Key" = [guid]::NewGuid().ToString() }
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/v1/apps/$($c.app_id)/messages" -Headers $h -ContentType "application/json" -Body '{"event_type":"order.created","data":{"order_id":2}}'
```

Send the same `Idempotency-Key` twice: the second answer is the first message, not a new one.

## 4. Checklist

- [ ] Log in, log out, wrong password is refused.
- [ ] Applications: create, rename, delete.
- [ ] Event types: create, archive; an endpoint filter naming an unknown type is refused.
- [ ] Endpoints: create (a `http://127.0.0.1` or `http://10.0.0.1` URL must be refused), edit
      filters, disable and enable, reveal and rotate the secret.
- [ ] Messages and attempts: the seeded message shows two attempts; the flaky endpoint retries.
- [ ] Replay one message, and replay an endpoint's failed messages.
- [ ] An endpoint on `/status/410` is disabled after one message, with a notice in Mailpit.
- [ ] API keys: create (shown once), revoke; a revoked key gets 401.
- [ ] Members: invite (email in Mailpit), accept, change role; a viewer cannot write.
- [ ] Audit log lists the actions above; Usage shows the counts.
- [ ] Portal link for an application opens the customer portal with only that application.
- [ ] Inbound source: create one, post to `/v1/in/<source_id>` signed and unsigned.
- [ ] A second tenant (rerun the seed) sees none of the first tenant's data.

## 5. Stop

```powershell
docker compose -f docker-compose.yml -f docker-compose.manual.yml stop receiver receiver-tunnel
```

Stop the tunnel when you are done: anyone who learns the URL can post to the receiver.
`docker compose down` stops the rest and keeps the database; `down -v` also deletes it.
