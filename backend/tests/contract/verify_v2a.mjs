// FR-SEC-07: verify `v2a` fixtures with Node's built-in crypto, written from the spec (C.8.8).
import { createHash, createPublicKey, verify } from "node:crypto";
import { readFileSync } from "node:fs";

// SPKI DER prefix for a raw 32-byte ed25519 public key
const SPKI = Buffer.from("302a300506032b6570032100", "hex");

function check(c) {
  const h = c.headers;
  const key = createPublicKey({
    key: Buffer.concat([SPKI, Buffer.from(c.public_key.slice(5), "base64")]),
    format: "der",
    type: "spki",
  });
  const content = `${c.endpoint_id}.${h["webhook-id"]}.${h["webhook-timestamp"]}.`;
  const digest = createHash("sha256").update(content).update(Buffer.from(c.body, "utf8")).digest();
  return h["webhook-signature"].split(" ").some((sig) => {
    const [scheme, value] = sig.split(",");
    return scheme === "v2a" && verify(null, digest, key, Buffer.from(value, "base64"));
  });
}

const cases = JSON.parse(readFileSync(process.argv[2], "utf8"));
let failed = 0;
for (const c of cases) {
  const ok = check(c);
  const passed = ok === c.valid;
  if (!passed) failed++;
  console.log(`${passed ? "PASS" : "FAIL"} node-v2a: ${c.name} (verified=${ok})`);
}
process.exit(failed || cases.length === 0 ? 1 : 0);
