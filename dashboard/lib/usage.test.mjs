// Ranges and sums of the usage page (lib/usage.ts), all in UTC days.
import assert from "node:assert/strict";
import test from "node:test";

import { dailyMessages, monthMessages, usageRange } from "./usage.ts";

const day = (date, messages_accepted) => ({ date, messages_accepted, delivery_attempts: 0, bytes_delivered: 0 });

test("usageRange covers 30 days and never less than the current month", () => {
  assert.deepEqual(usageRange(new Date("2026-12-19T23:30:00Z")), { since: "2026-11-20", until: "2026-12-19" });
  assert.deepEqual(usageRange(new Date("2026-12-31T12:00:00Z")), { since: "2026-12-01", until: "2026-12-31" });
  assert.deepEqual(usageRange(new Date("2026-03-01T00:00:00Z")), { since: "2026-01-31", until: "2026-03-01" });
});

test("monthMessages counts only the month the limit is for", () => {
  const days = [day("2026-11-30", 5), day("2026-12-01", 2), day("2026-12-19", 3)];
  assert.equal(monthMessages(days, "2026-12-19"), 5);
  assert.equal(monthMessages([], "2026-12-19"), 0);
});

test("dailyMessages fills the days without usage with 0, both ends included", () => {
  assert.deepEqual(dailyMessages([day("2026-12-01", 4)], "2026-11-30", "2026-12-02"), [
    { date: "2026-11-30", value: 0 }, { date: "2026-12-01", value: 4 }, { date: "2026-12-02", value: 0 },
  ]);
});
