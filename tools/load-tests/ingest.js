// Ingestion load test (NFR-PERF-01, NFR-PERF-02), k6 in its Docker image:
//   docker run --rm --network whbench_default -v "$PWD/tools/load-tests:/s" -e RATE=500 -e DURATION=2m \
//     grafana/k6:2.4.0 run /s/ingest.js
// setup() registers a fresh tenant with one application, one event type and ENDPOINTS endpoints
// on the benchmark receiver, then messages are sent at a constant RATE per second.
import http from "k6/http";
import { check } from "k6";
import exec from "k6/execution";

const BASE = __ENV.BASE || "http://caddy:8080";
const RATE = Number(__ENV.RATE || 500);
const ENDPOINTS = Number(__ENV.ENDPOINTS || 2);
const RECEIVER = __ENV.RECEIVER || "http://203.0.114.10:9000/ok";
const DATA_BYTES = Number(__ENV.DATA_BYTES || 1024);

export const options = {
  scenarios: {
    ingest: {
      executor: "constant-arrival-rate",
      rate: RATE,
      timeUnit: "1s",
      duration: __ENV.DURATION || "2m",
      preAllocatedVUs: Number(__ENV.VUS || 200),
      maxVUs: Number(__ENV.MAX_VUS || 1000),
    },
  },
  summaryTrendStats: ["avg", "p(50)", "p(95)", "p(99)", "max"],
};

function post(path, body, headers) {
  const res = http.post(`${BASE}${path}`, JSON.stringify(body), {
    headers: Object.assign({ "Content-Type": "application/json" }, headers),
  });
  if (res.status >= 300) throw new Error(`${path}: ${res.status} ${res.body}`);
  return res.json();
}

export function setup() {
  const email = __ENV.EMAIL || `bench-${Date.now()}@example.com`; // lists.js logs in with it
  const reg = post("/v1/auth/register", { email, password: "benchmark-password-1", tenant_name: "bench" });
  const session = { Authorization: `Bearer ${reg.session_token}`, "X-Tenant-Id": reg.tenant.id };
  const scopes = ["applications:write", "event_types:write", "endpoints:write", "messages:write", "messages:read"];
  const key = post("/v1/api-keys", { name: "bench", scopes }, session).key;
  const auth = { Authorization: `Bearer ${key}` };
  const app = post("/v1/apps", { name: "bench" }, auth).id;
  post("/v1/event-types", { name: "bench.event" }, auth);
  const endpoints = [];
  for (let i = 0; i < ENDPOINTS; i++) {
    endpoints.push(post(`/v1/apps/${app}/endpoints`, { url: RECEIVER, filters: ["*"] }, auth).id);
  }
  console.log(`tenant=${reg.tenant.id} app=${app} endpoints=${endpoints.join(",")}`);
  return { key, app, padding: "x".repeat(DATA_BYTES) };
}

export default function (s) {
  const res = http.post(
    `${BASE}/v1/apps/${s.app}/messages`,
    JSON.stringify({ event_type: "bench.event", data: { n: exec.scenario.iterationInTest, padding: s.padding } }),
    {
      headers: {
        Authorization: `Bearer ${s.key}`,
        "Content-Type": "application/json",
        "Idempotency-Key": `bench-${exec.scenario.iterationInTest}-${s.app}`,
      },
    },
  );
  check(res, { "202": (r) => r.status === 202 });
}
