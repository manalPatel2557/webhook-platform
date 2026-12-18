// When polling a replay task stops, and the text after a single replay (lib/replay.ts).
import assert from "node:assert/strict";
import test from "node:test";

import { isOpen, replayResult } from "./replay.ts";

test("polling goes on only while the task is pending or running", () => {
  assert.deepEqual(["pending", "running", "done", "failed", "new status", undefined].map(isOpen),
    [true, true, false, false, false, false]);
});

test("replayResult says when nothing was replayed", () => {
  assert.match(replayResult(0), /^Nothing was replayed/);
  assert.equal(replayResult(1), "Replay queued for 1 endpoint.");
  assert.equal(replayResult(2), "Replay queued for 2 endpoints.");
});
