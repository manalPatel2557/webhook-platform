#!/usr/bin/env sh
# Live checks of the cluster scripts/k8s-up.* made: roles, mTLS, network policies, delivery through
# the egress proxy, autoscaling (NFR-SCAL-04, NFR-SEC-03, NFR-SEC-08, NFR-SEC-10).
# Only for a test cluster: it registers a tenant, posts one message to https://example.com and adds
# a backlog of jobs to a host that does not exist. Run from the repository root with KUBECONFIG set
# to the cluster's file (k8s-up prints it):  KUBECONFIG=... sh scripts/k8s-smoke.sh
set -eu
export MSYS_NO_PATHCONV=1
: "${KUBECONFIG:?set KUBECONFIG to the test cluster, so the current context is never used by accident}"
k() { kubectl -n webhook-platform "$@"; }
failed=0
check() { if [ "$2" = "$3" ]; then echo "PASS $1: $2"; else echo "FAIL $1: got '$2', want '$3'"; failed=1; fi; }
sql() { k exec postgres-0 -- psql -U webhook_bootstrap -d webhooks -tAc "$1"; }
# runs Python in a running pod, so under that pod's certificate, secrets and network policy
py() { k exec -i "deployment/$1" -- python - ; }

check "login roles that are superusers or bypass RLS" \
  "$(sql "SELECT count(*) FROM pg_roles WHERE rolname LIKE 'webhook%' AND rolcanlogin AND (rolsuper OR rolbypassrls) AND rolname <> 'webhook_bootstrap'")" 0
check "webhook_scaler may read tables" "$(sql "SELECT has_table_privilege('webhook_scaler','delivery_jobs','SELECT')")" f
check "connections to postgres without TLS" \
  "$(sql "SELECT count(*) FROM pg_stat_ssl s JOIN pg_stat_activity a USING (pid) WHERE a.client_addr IS NOT NULL AND NOT s.ssl")" 0
check "pods with a Kubernetes API token" "$(k get pods -o jsonpath='{.items[*].spec.automountServiceAccountToken}' | tr ' ' '\n' | grep -vc false || true)" 0

echo "== worker: what it can reach"
py worker <<'P' || failed=1
import socket, ssl, sys, urllib.request
bad = 0
def reach(host, port):
    try:
        socket.create_connection((host, port), timeout=4).close()
        return True
    except OSError:
        return False
for host, port, want in (("postgres", 5432, True), ("egress-proxy", 8444, True), ("valkey", 6379, False),
                         ("management-api", 8000, False), ("1.1.1.1", 443, False),
                         ("kubernetes.default.svc", 443, False)):
    got = reach(host, port); bad += got != want
    print("PASS" if got == want else "FAIL", f"worker -> {host}:{port}", "open" if got else "blocked")
tls = ssl.create_default_context(cafile="/certs/ca.crt")
try:
    urllib.request.urlopen("https://egress-proxy:8444/healthz", timeout=5, context=tls)
    bad += 1; print("FAIL egress proxy accepts a client without a certificate")
except OSError as error:
    print("PASS egress proxy refuses a client without a certificate", type(error).__name__)
sys.exit(bad > 0)
P

echo "== a pod with no policy of its own"
k delete pod stranger --ignore-not-found >/dev/null
k run stranger --image=webhook-platform/backend:local --restart=Never --attach --rm -q --overrides='
{"spec":{"automountServiceAccountToken":false,"securityContext":{"runAsNonRoot":true,"seccompProfile":{"type":"RuntimeDefault"}},
"containers":[{"name":"stranger","image":"webhook-platform/backend:local","securityContext":{"allowPrivilegeEscalation":false,"capabilities":{"drop":["ALL"]}},
"command":["python","-c","import socket,sys,time\ntime.sleep(8)\nbad=0\nfor h,p in ((\"postgres\",5432),(\"caddy\",8080),(\"management-api\",8000),(\"1.1.1.1\",443)):\n  try:\n    socket.create_connection((h,p),timeout=4).close(); bad+=h!=\"caddy\"; print(h,\"open\")\n  except OSError as e: print(\"PASS stranger ->\",h,\"blocked\")\nsys.exit(bad)"]}]}}' || { echo "FAIL a stranger reached something"; failed=1; }

if k run root --image=webhook-platform/backend:local --restart=Never --overrides='{"spec":{"securityContext":{"runAsUser":0}}}' >/dev/null 2>&1; then
  echo "FAIL a root pod was admitted"; failed=1; k delete pod root >/dev/null
else echo "PASS a root pod is refused"; fi

echo "== delivery through the front proxy and the egress proxy"
k port-forward service/caddy "${SMOKE_PORT:-18001}:8080" >/dev/null 2>&1 &
forward=$!
trap 'kill $forward 2>/dev/null || true' EXIT
U="http://127.0.0.1:${SMOKE_PORT:-18001}"
i=0; until curl -fsS "$U/readyz" >/dev/null 2>&1; do i=$((i+1)); [ $i -lt 30 ] || break; sleep 1; done
check "dashboard page" "$(curl -s -o /dev/null -w '%{http_code}' "$U/login")" 200
id=$(od -An -N12 -tx1 /dev/urandom | tr -d ' \n')
field() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" | head -1; }
post() { curl -sS -X POST "$U$1" -H 'content-type: application/json' -H "authorization: Bearer ${token:-}" -H "x-tenant-id: ${tenant:-}" -d "$2"; }
check "dashboard reaches the management API (register)" "$(curl -s -o /dev/null -w '%{http_code}' -X POST "$U/api/session" \
  -H 'content-type: application/json' -H 'x-dashboard: 1' \
  -d "{\"mode\":\"register\",\"email\":\"$id@example.com\",\"password\":\"$id\",\"tenant_name\":\"Smoke\"}")" 200
login=$(post /v1/auth/login "{\"email\":\"$id@example.com\",\"password\":\"$id\"}")
token=$(echo "$login" | field session_token)
tenant=$(echo "$login" | field tenant_id)
app=$(post /v1/apps '{"name":"Smoke"}' | grep -o 'app_[0-9A-Z]*' | head -1)
post /v1/event-types '{"name":"smoke.ping"}' >/dev/null
post "/v1/apps/$app/endpoints" '{"url":"https://example.com/","filters":["*"]}' >/dev/null
check "a private endpoint is refused" "$(post "/v1/apps/$app/endpoints" '{"url":"https://postgres:5432/","filters":["*"]}' | grep -o private_address | head -1)" private_address
post "/v1/apps/$app/messages" '{"event_type":"smoke.ping","data":{"n":1}}' >/dev/null
i=0; status=""
while [ -z "$status" ] && [ $i -lt 60 ]; do
  status=$(sql "SELECT status_code FROM delivery_attempts WHERE tenant_id = '$tenant' ORDER BY started_at LIMIT 1"); i=$((i+1)); sleep 1
done
echo "example.com answered the delivery with HTTP ${status:-nothing}"
case "$status" in [2-5][0-9][0-9]) echo "PASS an attempt left through the egress proxy";; *) echo "FAIL no attempt"; failed=1;; esac

echo "== autoscaling"
check "workers before" "$(k get deployment worker -o jsonpath='{.spec.replicas}')" 1
message=$(sql "SELECT id FROM messages WHERE tenant_id = '$tenant' LIMIT 1")
# 2000 endpoints at a host name that does not resolve: nobody is sent anything, and each endpoint's
# breaker opens after a few failures, so one endpoint alone would leave nothing due
sql "INSERT INTO endpoints (tenant_id, id, application_id, url)
     SELECT '$tenant', 'ep_' || lpad(upper(to_hex(n)), 26, '0'), '$app', 'https://no-such-host.invalid/'
     FROM generate_series(0, 1999) n"
sql "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status)
     SELECT '$tenant', 'job_' || lpad(upper(to_hex(n)), 26, '0'), '$message',
            'ep_' || lpad(upper(to_hex(n % 2000)), 26, '0'), 'pending'
     FROM generate_series(1, 30000) n"
i=0; most=1
while [ "$most" -lt 10 ] && [ $i -lt 36 ]; do
  n=$(k get deployment worker -o jsonpath='{.spec.replicas}'); [ "$n" -gt "$most" ] && most=$n; i=$((i+1)); sleep 5
done
[ "$most" = 10 ] && echo "PASS KEDA scaled the workers to $most" || { echo "FAIL workers stayed at $most"; failed=1; }
k rollout status deployment/worker --timeout=180s >/dev/null || failed=1
check "ready workers" "$(k get deployment worker -o jsonpath='{.status.readyReplicas}')" 10
for role in worker ingestion-api management-api partitions; do
  logs=$(k logs -l app="$role" --tail=-1 --since=5m)  # by itself: a failed kubectl ends the run here
  check "$role pods refused a database connection" \
    "$(echo "$logs" | grep -c 'too many clients\|remaining connection slots' || true)" 0
done
i=0  # under full load until the backlog's breakers are open: a pod that is too small dies late
while [ "$(sql 'SELECT lookup.due_job_count(250)')" != 0 ] && [ $i -lt 36 ]; do i=$((i+1)); sleep 5; done
restarts=$(k get pods -l 'app in (worker,egress-proxy,ingestion-api,management-api,caddy,dashboard,valkey,postgres)' \
  -o jsonpath='{.items[*].status.containerStatuses[*].restartCount}')
check "containers killed or restarted" "$(echo "$restarts" | tr ' ' '\n' | grep -vc '^0$' || true)" 0
[ "$failed" = 0 ] && echo "PASS kubernetes"
exit "$failed"
