// Browser-side API helpers (lib/api.ts) and act() (lib/useLoad.ts), with fetch stubbed.
// Run: npm test (node's built-in runner; Node 22.18+ strips the TypeScript types itself).
import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";

import { api, portal, session } from "./api.ts";
import { act } from "./useLoad.ts";

let calls;
let reply;

beforeEach(() => {
  calls = [];
  reply = () => new Response(JSON.stringify({ ok: true }), { status: 200 });
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    return reply();
  };
});

afterEach(() => {
  delete globalThis.window;
  delete globalThis.document;
});

const errorBody = (status, message) =>
  new Response(JSON.stringify({ error: { code: "x", message } }), { status });

test("api GET goes through the proxy without the write header", async () => {
  assert.deepEqual(await api("/v1/apps"), { ok: true });
  assert.equal(calls[0].url, "/api/proxy/v1/apps");
  assert.equal(calls[0].init.method, "GET");
  assert.deepEqual(calls[0].init.headers, {});
  assert.equal(calls[0].init.body, undefined);
});

test("api writes send x-dashboard (CSRF) and a JSON body", async () => {
  await api("/v1/apps", "POST", { name: "Shop" });
  assert.equal(calls[0].init.headers["x-dashboard"], "1");
  assert.equal(calls[0].init.headers["content-type"], "application/json");
  assert.equal(calls[0].init.body, '{"name":"Shop"}');
});

test("api returns undefined on 204", async () => {
  reply = () => new Response(null, { status: 204 });
  assert.equal(await api("/v1/apps/a", "DELETE"), undefined);
});

test("api throws the API's error message with the status", async () => {
  reply = () => errorBody(409, "Name taken.");
  await assert.rejects(api("/v1/apps", "POST", {}), { status: 409, message: "Name taken." });
});

test("api falls back to the status text when the error body is not JSON", async () => {
  reply = () => new Response("<html>", { status: 502, statusText: "Bad Gateway" });
  await assert.rejects(api("/v1/apps"), { status: 502, message: "Bad Gateway" });
});

test("api sends the browser to /login on 401 and still rejects", async () => {
  globalThis.window = { location: { href: "/apps" } };
  reply = () => errorBody(401, "Sign in.");
  await assert.rejects(api("/v1/apps"), { status: 401 });
  assert.equal(globalThis.window.location.href, "/login");
});

test("session always sends the write header to /api/session", async () => {
  await session("DELETE");
  assert.equal(calls[0].url, "/api/session");
  assert.equal(calls[0].init.headers["x-dashboard"], "1");
});

test("portal reads go straight to /v1 with no CSRF header", async () => {
  globalThis.document = { cookie: "wh_portal_csrf=abc" };
  await portal("/apps/app_1/endpoints");
  assert.equal(calls[0].url, "/v1/apps/app_1/endpoints");
  assert.equal(calls[0].init.credentials, "same-origin");
  assert.deepEqual(calls[0].init.headers, {});
});

test("portal writes echo the decoded CSRF cookie (FR-POR-03)", async () => {
  globalThis.document = { cookie: "other=1; wh_portal_csrf=a%2Fb" };
  await portal("/apps/app_1/endpoints", "POST", { url: "https://x" });
  assert.equal(calls[0].init.headers["x-csrf-token"], "a/b");
  assert.equal(calls[0].init.headers["content-type"], "application/json");
});

test("portal writes without a CSRF cookie send an empty token (the API refuses it)", async () => {
  globalThis.document = { cookie: "" };
  await portal("/apps/app_1/endpoints", "POST", {});
  assert.equal(calls[0].init.headers["x-csrf-token"], "");
});

test("act clears the error, runs the action and reloads", async () => {
  const errors = [];
  let reloads = 0;
  await act((m) => errors.push(m), () => reloads++)(async () => {});
  assert.deepEqual(errors, [""]);
  assert.equal(reloads, 1);
});

test("act shows the error and does not reload when the action fails", async () => {
  const errors = [];
  let reloads = 0;
  await act((m) => errors.push(m), () => reloads++)(async () => {
    throw { status: 403, message: "Forbidden." };
  });
  assert.deepEqual(errors, ["", "Forbidden."]);
  assert.equal(reloads, 0);
});
