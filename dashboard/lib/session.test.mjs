// Server-side cookie helpers (lib/session.ts), with next/headers mocked (FR-AUTH-03).
// Run: npm test (requires --experimental-test-module-mocks and Node 22.18+).
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { afterEach, beforeEach, mock, test } from "node:test";

// Node ESM has no extensionless resolution for next/headers (next/package.json lacks "exports");
// map it to next/headers.js so mock.module intercepts both the mock setup and session.ts.
registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier === "next/headers") return nextResolve("next/headers.js", context);
    return nextResolve(specifier, context);
  },
});

let sets;
let deletes;
let stored;
let incomingHeaders;
const realFetch = globalThis.fetch;

const jar = {
  set(name, value, options) {
    sets.push({ name, value, options });
  },
  delete(arg) {
    deletes.push(typeof arg === "string" ? { name: arg, path: "/" } : { ...arg, path: arg.path ?? "/" });
  },
  get(name) {
    const value = stored.get(name);
    return value === undefined ? undefined : { name, value };
  },
};

mock.module("next/headers", {
  namedExports: {
    cookies: async () => jar,
    headers: async () => new Headers(incomingHeaders),
  },
});

const { callApi, clearSession, saveTokens, setTenant } = await import("./session.ts");

beforeEach(() => {
  sets = [];
  deletes = [];
  stored = new Map();
  incomingHeaders = {};
});

afterEach(() => {
  globalThis.fetch = realFetch;
});

test("saveTokens sets wh_refresh on /api and clearSession deletes each cookie at its path (FR-AUTH-03)", async () => {
  await saveTokens({
    session_token: "acc_tok",
    expires_at: "2027-01-01T00:00:00Z",
    refresh_token: "ref_tok",
    refresh_expires_at: "2027-02-01T00:00:00Z",
  });
  await setTenant("ten_1");
  await clearSession();

  const setByName = new Map(sets.map((c) => [c.name, c]));
  assert.equal(setByName.get("wh_access")?.options?.path, "/");
  assert.equal(setByName.get("wh_refresh")?.options?.path, "/api");
  assert.equal(setByName.get("wh_tenant")?.options?.path, "/");

  const delByName = new Map(deletes.map((c) => [c.name, c]));
  assert.equal(delByName.get("wh_access")?.path, "/");
  assert.equal(delByName.get("wh_refresh")?.path, "/api");
  assert.equal(delByName.get("wh_tenant")?.path, "/");
});

test("parallel 401s share one refresh call and do not trip reuse detection", async () => {
  stored.set("wh_access", "acc_expired");
  stored.set("wh_refresh", "ref_parallel_1");
  incomingHeaders = { "x-forwarded-for": "198.51.100.42" };

  let refreshCalls = 0;
  let releaseRefresh;
  const refreshGate = new Promise((resolve) => {
    releaseRefresh = resolve;
  });

  globalThis.fetch = async (url, init) => {
    if (String(url).endsWith("/v1/auth/refresh")) {
      refreshCalls += 1;
      assert.equal(new Headers(init?.headers).get("x-forwarded-for"), "198.51.100.42");
      if (refreshCalls > 1) {
        return Response.json({ error: { code: "unauthenticated" } }, { status: 401 });
      }
      await refreshGate;
      return Response.json({
        session_token: "acc_fresh",
        expires_at: "2027-01-01T00:00:00Z",
        refresh_token: "ref_parallel_2",
        refresh_expires_at: "2027-02-01T00:00:00Z",
      });
    }
    const auth = new Headers(init?.headers).get("authorization");
    if (auth === "Bearer acc_fresh") {
      return Response.json({ ok: true, path: String(url) });
    }
    return new Response(null, { status: 401 });
  };

  const p1 = callApi("/v1/apps");
  const p2 = callApi("/v1/api-keys");
  // Let both requests reach the 401 -> refresh() gate before resolving the single upstream refresh.
  await new Promise((resolve) => setTimeout(resolve, 10));
  releaseRefresh();

  const [r1, r2] = await Promise.all([p1, p2]);
  assert.equal(r1.status, 200);
  assert.equal(r2.status, 200);
  assert.equal(refreshCalls, 1);
  // Both parallel requests wrote the rotated cookies into their own responses.
  assert.equal(sets.filter((c) => c.name === "wh_refresh" && c.value === "ref_parallel_2").length, 2);

  // Reusing the old refresh token AFTER the refresh finishes still trips reuse detection.
  const r3 = await callApi("/v1/audit-events");
  assert.equal(r3.status, 401);
  assert.equal(refreshCalls, 2);
  assert.equal(deletes.some((d) => d.name === "wh_refresh" && d.path === "/api"), true);
});

test("failed refresh clears session cookies", async () => {
  stored.set("wh_access", "acc_expired");
  stored.set("wh_refresh", "ref_revoked");
  globalThis.fetch = async (url) => {
    if (String(url).endsWith("/v1/auth/refresh")) {
      return new Response(null, { status: 401 });
    }
    return new Response(null, { status: 401 });
  };
  const res = await callApi("/v1/apps");
  assert.equal(res.status, 401);
  assert.deepEqual(
    deletes.map((d) => [d.name, d.path]),
    [
      ["wh_access", "/"],
      ["wh_refresh", "/api"],
      ["wh_tenant", "/"],
    ],
  );
});
