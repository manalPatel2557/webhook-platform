// NFR-COMP-01: verify the fixtures with the official JavaScript library (`standardwebhooks`).
import { readFileSync } from "node:fs";
import { Webhook } from "standardwebhooks";

const cases = JSON.parse(readFileSync(process.argv[2], "utf8"));
let failed = 0;
for (const c of cases) {
  let ok = true;
  try {
    new Webhook(c.secret).verify(c.body, c.headers);
  } catch {
    ok = false;
  }
  const passed = ok === c.valid;
  if (!passed) failed++;
  console.log(`${passed ? "PASS" : "FAIL"} javascript: ${c.name} (verified=${ok})`);
}
process.exit(failed || cases.length === 0 ? 1 : 0);
