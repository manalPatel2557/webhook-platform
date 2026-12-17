// FR-SEC-08: verify `mldsa65` fixtures with Node >=24.7 built-in OpenSSL 3.5 crypto.
import { createHash, createPublicKey, verify } from "node:crypto";
import { readFileSync } from "node:fs";

// SPKI DER prefix for raw 1952-byte FIPS 204 ML-DSA-65 public key (OID 2.16.840.1.101.3.4.3.18)
const SPKI = Buffer.from("308207b2300b0609608648016503040312038207a100", "hex");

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
    return scheme === "mldsa65" && verify(null, digest, key, Buffer.from(value, "base64"));
  });
}

const cases = JSON.parse(readFileSync(process.argv[2], "utf8"));
let failed = 0;
for (const c of cases) {
  const ok = check(c);
  const passed = ok === c.valid;
  if (!passed) failed++;
  console.log(`${passed ? "PASS" : "FAIL"} node-mldsa65: ${c.name} (verified=${ok})`);
}
process.exit(failed || cases.length === 0 ? 1 : 0);
