// List query load test (NFR-PERF-04): run after ingest.js has stored at least 1M attempts.
//   docker run --rm --network whbench_default -v "$PWD/tools/load-tests:/s" -e EMAIL=<ingest EMAIL> \
//     grafana/k6:2.4.0 run /s/lists.js
// Logs in as the ingest tenant, then pages through messages and reads attempt lists at RATE/s.
import http from "k6/http";
import { check } from "k6";

const BASE = __ENV.BASE || "http://caddy:8080";

export const options = {
  scenarios: {
    lists: {
      executor: "constant-arrival-rate",
      rate: Number(__ENV.RATE || 20),
      timeUnit: "1s",
      duration: __ENV.DURATION || "2m",
      preAllocatedVUs: 50,
      maxVUs: 200,
    },
  },
  summaryTrendStats: ["avg", "p(50)", "p(95)", "p(99)", "max"],
};

function call(method, path, body, headers) {
  const res = http.request(method, `${BASE}${path}`, body && JSON.stringify(body), {
    headers: Object.assign({ "Content-Type": "application/json" }, headers),
  });
  if (res.status >= 300) throw new Error(`${path}: ${res.status} ${res.body}`);
  return res.json();
}

export function setup() {
  const login = call("POST", "/v1/auth/login", { email: __ENV.EMAIL, password: "benchmark-password-1" });
  const tenant = login.memberships[0].tenant_id;
  const session = { Authorization: `Bearer ${login.session_token}`, "X-Tenant-Id": tenant };
  const key = call("POST", "/v1/api-keys", { name: "lists", scopes: ["applications:read", "endpoints:read", "messages:read"] }, session).key;
  const auth = { Authorization: `Bearer ${key}` };
  const app = call("GET", "/v1/apps", null, auth).data[0].id;
  const endpoints = call("GET", `/v1/apps/${app}/endpoints`, null, auth).data.map((e) => e.id);
  // message IDs spread over the whole data set: walk 50 pages of 100, keep the last of each page
  const messages = [];
  let cursor = "";
  for (let i = 0; i < 50; i++) {
    const page = call("GET", `/v1/apps/${app}/messages?limit=100${cursor}`, null, auth);
    messages.push(page.data[page.data.length - 1].id);
    if (!page.next_cursor) break;
    cursor = `&cursor=${page.next_cursor}`;
  }
  return { key, app, endpoints, messages };
}

function get(s, path, name) {
  const res = http.get(`${BASE}${path}`, { headers: { Authorization: `Bearer ${s.key}` }, tags: { name } });
  check(res, { "200": (r) => r.status === 200 });
}

export default function (s) {
  const pick = (list) => list[Math.floor(Math.random() * list.length)];
  get(s, `/v1/apps/${s.app}/messages?limit=100`, "messages");
  get(s, `/v1/apps/${s.app}/messages/${pick(s.messages)}/attempts`, "message_attempts");
  get(s, `/v1/apps/${s.app}/endpoints/${pick(s.endpoints)}/attempts?limit=100`, "endpoint_attempts");
}
