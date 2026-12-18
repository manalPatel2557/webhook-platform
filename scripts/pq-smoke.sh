#!/usr/bin/env sh
# Names the TLS group the post-quantum front proxy negotiates with a hybrid and a classic client,
# and checks that TLS 1.2 is refused (NFR-SEC-09). Needs no running stack and removes what it starts.
# Run from the repository root:  sh scripts/pq-smoke.sh
set -eu
export MSYS_NO_PATHCONV=1  # Git Bash on Windows: keep container paths as written
root=$(pwd -W 2>/dev/null || pwd)
name="whpq-$$"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
# as the caddy-pq service of docker-compose.yml runs it
docker run -d --name "$name" --user 1000:1000 --read-only --cap-drop ALL \
  --tmpfs /data:uid=1000,gid=1000 --tmpfs /config:uid=1000,gid=1000 \
  -v "$root/infra/caddy/Caddyfile.pq:/etc/caddy/Caddyfile:ro" caddy:2.11-alpine >/dev/null
docker run --rm -i --network "container:$name" python:3.12-slim sh -s <<'CLIENT'  # OpenSSL 3.5
hello() { echo | timeout 10 openssl s_client -connect 127.0.0.1:8443 "$@" 2>&1 || true; }
n=0
until hello -noservername | grep -q 'BEGIN CERTIFICATE'; do
  n=$((n + 1)); [ "$n" -lt 30 ] || { echo "FAIL no certificate is served"; exit 1; }
  sleep 1
done
bad=0
check() {  # name, expected text, s_client arguments
  what=$1 want=$2; shift 2
  if hello "$@" | grep -q "$want"; then echo "PASS $what"; else echo "FAIL $what"; bad=1; fi
}
check "hybrid client: X25519MLKEM768" 'group: X25519MLKEM768' -servername localhost -groups X25519MLKEM768:X25519
check "classic client: X25519" 'group: X25519$\|Peer Temp Key: X25519,' -servername localhost -groups X25519
check "a client without a server name" 'group: X25519MLKEM768' -noservername
check "a client with another server name" 'group: X25519MLKEM768' -servername hooks.example.com
check "TLS 1.2 is refused" 'alert protocol version' -servername localhost -tls1_2
exit "$bad"
CLIENT
echo "PASS post-quantum TLS"
