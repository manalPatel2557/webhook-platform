// Proxy path validation and response header forwarding (Defect 5 and Retry-After).
import assert from "node:assert/strict";
import test from "node:test";

import { buildProxyPath, proxyResponseHeaders } from "./proxy.ts";

test("buildProxyPath rejects traversal, encoded dots, slashes, and empty paths", () => {
  assert.equal(buildProxyPath([]), null);
  assert.equal(buildProxyPath(["..", "healthz"]), null);
  assert.equal(buildProxyPath([".", "apps"]), null);
  assert.equal(buildProxyPath(["%2e%2e", "metrics"]), null);
  assert.equal(buildProxyPath(["%252e%252e", "metrics"]), null);
  assert.equal(buildProxyPath(["apps", "..", "tenant"]), null);
  assert.equal(buildProxyPath(["apps", "a/b"]), null);
  assert.equal(buildProxyPath(["apps", "a\\b"]), null);
  assert.equal(buildProxyPath(["apps", ""]), null);
  assert.equal(buildProxyPath(["apps", "%ZZ"]), null);
  assert.equal(buildProxyPath(["apps", "app_1", "endpoints"]), "/v1/apps/app_1/endpoints");
});

test("proxyResponseHeaders preserves Retry-After and Idempotent-Replayed", () => {
  const upstream = new Headers({
    "content-type": "application/json",
    "retry-after": "17",
    "idempotent-replayed": "true",
  });
  const headers = proxyResponseHeaders(upstream);
  assert.equal(headers.get("retry-after"), "17");
  assert.equal(headers.get("idempotent-replayed"), "true");
  assert.equal(headers.get("cache-control"), "no-store");
});
