// Form -> request body mapping (lib/forms.ts), with the field names of backend/openapi.json.
import assert from "node:assert/strict";
import test from "node:test";

import { endpointPatch, eventTypePatch, inboundSource, newEndpoint, newEventType, parseJsonObject, showJson } from "./forms.ts";

function form(fields) {
  const data = new FormData();
  for (const [name, value] of Object.entries(fields)) data.set(name, value);
  return data;
}

test("parseJsonObject: empty is null, anything but an object is refused", () => {
  assert.equal(parseJsonObject("  ", "Schema"), null);
  assert.deepEqual(parseJsonObject('{"type":"object"}', "Schema"), { type: "object" });
  assert.throws(() => parseJsonObject("{", "Schema"), /^Error: Schema is not valid JSON: /);
  for (const other of ["[]", "null", "1", '"x"']) {
    assert.throws(() => parseJsonObject(other, "Schema"), /Schema must be a JSON object\./);
  }
});

test("newEventType sends null for an empty description and schema", () => {
  assert.deepEqual(newEventType(form({ name: " invoice.paid ", description: "", schema: "" })),
    { name: "invoice.paid", description: null, schema: null });
});

test("eventTypePatch sends the schema only when it was edited; empty removes it", () => {
  const current = { schema: { type: "object" } };
  const shown = showJson(current.schema);
  assert.deepEqual(eventTypePatch(form({ description: "Paid", schema: shown }), current), { description: "Paid" });
  assert.deepEqual(eventTypePatch(form({ description: "Paid", schema: shown.replaceAll("\n", "\r\n") }), current),
    { description: "Paid" });
  assert.deepEqual(eventTypePatch(form({ description: "", schema: "" }), current), { description: null, schema: null });
  assert.deepEqual(eventTypePatch(form({ description: "", schema: '{"a":1}' }), current),
    { description: null, schema: { a: 1 } });
});

test("newEndpoint: http is the default kind and * the default filter", () => {
  assert.deepEqual(newEndpoint(form({ url: "https://a.example/h", filters: "" })),
    { kind: "http", url: "https://a.example/h", filters: ["*"], ordered: false, transform: null });
  assert.deepEqual(
    newEndpoint(form({ kind: "http", url: "https://a.example/h", filters: "a.b, c.*,", ordered: "on", transform: '{"id":{"$path":"id"}}' })),
    { kind: "http", url: "https://a.example/h", filters: ["a.b", "c.*"], ordered: true, transform: { id: { $path: "id" } } },
  );
});

test("newEndpoint: s3 sends its own block, the secret key untouched", () => {
  const body = newEndpoint(form({ kind: "s3", url: "https://s3.example", filters: "*", bucket: "b", region: "", prefix: "", access_key_id: "AK", secret_access_key: " s " }));
  assert.deepEqual(body, {
    kind: "s3", url: "https://s3.example", filters: ["*"], ordered: false, transform: null,
    s3: { bucket: "b", region: "us-east-1", prefix: "", access_key_id: "AK", secret_access_key: " s " },
  });
});

test("newEndpoint: kafka sends brokers as a list, no url, null for empty SASL fields", () => {
  const fields = { kind: "kafka", filters: "", brokers: "k1:9092, k2:9092", topic: "t", sasl_username: "", sasl_password: "" };
  assert.deepEqual(newEndpoint(form(fields)), {
    kind: "kafka", filters: ["*"], ordered: false, transform: null,
    kafka: { brokers: ["k1:9092", "k2:9092"], topic: "t", sasl_username: null, sasl_password: null, tls: false },
  });
  assert.deepEqual(newEndpoint(form({ ...fields, sasl_username: "u", sasl_password: "p", tls: "on" })).kafka,
    { brokers: ["k1:9092", "k2:9092"], topic: "t", sasl_username: "u", sasl_password: "p", tls: true });
});

test("endpointPatch sends the url and the transform only when they changed", () => {
  const current = { url: "https://a.example/h", transform: { a: 1 } };
  const same = { url: current.url, filters: "x.y", transform: showJson(current.transform) };
  assert.deepEqual(endpointPatch(form(same), current), { filters: ["x.y"], ordered: false });
  assert.deepEqual(endpointPatch(form({ ...same, url: "https://b.example", ordered: "on", transform: "" }), current),
    { url: "https://b.example", filters: ["x.y"], ordered: true, transform: null });
  // kafka: the form has no url field
  assert.deepEqual(endpointPatch(form({ filters: "x.y", transform: "" }), { url: "kafka://k/t", transform: null }),
    { filters: ["x.y"], ordered: false });
});

test("inboundSource: header and encoding only with hmac_sha256, secret only when typed", () => {
  const fields = { name: "Stripe", event_type: "invoice.paid", scheme: "standard_v1", secret: "" };
  assert.deepEqual(inboundSource(form(fields)), { name: "Stripe", event_type: "invoice.paid", scheme: "standard_v1" });
  assert.deepEqual(
    inboundSource(form({ ...fields, scheme: "hmac_sha256", header_name: "x-signature", encoding: "hex", secret: " s " })),
    { name: "Stripe", event_type: "invoice.paid", scheme: "hmac_sha256", header_name: "x-signature", encoding: "hex", secret: " s " },
  );
});

test("inboundSource: a patch leaves out an unchanged event type", () => {
  const fields = { name: "New name", event_type: "invoice.paid", scheme: "standard_v1", secret: "" };
  assert.deepEqual(inboundSource(form(fields), { event_type: "invoice.paid" }), { name: "New name", scheme: "standard_v1" });
  assert.equal(inboundSource(form(fields), { event_type: "a.b" }).event_type, "invoice.paid");
});
