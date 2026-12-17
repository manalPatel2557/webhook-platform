// Server-side cookie helpers (lib/session.ts), with next/headers mocked (FR-AUTH-03).
// Run: npm test (requires --experimental-test-module-mocks and Node 22.18+).
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { beforeEach, mock, test } from "node:test";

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

const jar = {
  set(name, value, options) {
    sets.push({ name, value, options });
  },
  delete(arg) {
    deletes.push(typeof arg === "string" ? { name: arg, path: "/" } : { ...arg, path: arg.path ?? "/" });
  },
  get() {
    return undefined;
  },
};

mock.module("next/headers", {
  namedExports: {
    cookies: async () => jar,
    headers: async () => new Headers(),
  },
});

const { clearSession, saveTokens, setTenant } = await import("./session.ts");

beforeEach(() => {
  sets = [];
  deletes = [];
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
