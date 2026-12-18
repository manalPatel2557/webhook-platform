// Which controls a role sees (lib/role.ts). The API's own checks are tested in the backend.
import assert from "node:assert/strict";
import test from "node:test";

import { canWrite, isManager, roleIn } from "./role.ts";

const memberships = [
  { tenant_id: "ten_1", tenant_name: "One", role: "owner" },
  { tenant_id: "ten_2", tenant_name: "Two", role: "viewer" },
];

test("roleIn uses the selected tenant, not the first membership", () => {
  assert.equal(roleIn(memberships, "ten_2"), "viewer");
  assert.equal(roleIn(memberships, "ten_3"), "");
  assert.equal(roleIn(memberships, undefined), "");
});

test("viewers and unknown roles get no write controls", () => {
  assert.deepEqual(["owner", "admin", "developer", "viewer", "", undefined].map(canWrite),
    [true, true, true, false, false, false]);
  assert.deepEqual(["owner", "admin", "developer", "viewer", "", undefined].map(isManager),
    [true, true, false, false, false, false]);
});
