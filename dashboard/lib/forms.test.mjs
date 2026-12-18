// Form -> request body mapping (lib/forms.ts), with the field names of backend/openapi.json.
import assert from "node:assert/strict";
import test from "node:test";

import { eventTypePatch, newEventType, parseJsonObject, showJson } from "./forms.ts";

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
