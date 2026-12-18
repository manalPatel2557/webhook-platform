"use client";
// Add an endpoint of one kind (FR-DST-01, FR-DST-02) with ordered delivery (FR-DEL-15) and a
// transform (FR-TRN-01). Fields are uncontrolled, so credentials are never in React state; the
// API never returns them.
import { FormEvent, useState } from "react";
import { newEndpoint, type Json } from "@/lib/forms";

export default function EndpointForm({ run, create }:
  { run: (fn: () => Promise<unknown>) => void; create: (body: Json) => Promise<unknown> }) {
  const [kind, setKind] = useState("http");
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    run(async () => {
      await create(newEndpoint(new FormData(form)));
      form.reset(); // clears the credentials too
      setKind("http");
    });
  };
  return (
    <form className="card stack" onSubmit={submit}>
      <label>Destination
        <select name="kind" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="http">HTTP endpoint</option>
          <option value="s3">S3 bucket</option>
          <option value="kafka">Kafka topic</option>
        </select>
      </label>
      {kind !== "kafka" && (
        <label key={`url-${kind}`}>{kind === "s3" ? "S3 service URL" : "URL"} <input name="url" type="url" required maxLength={2048}
          placeholder={kind === "s3" ? "https://s3.example.com" : "https://example.com/webhooks"} /></label>
      )}
      {kind === "s3" && (
        <>
          <label>Bucket <input name="bucket" required maxLength={63} /></label>
          <label>Region <input name="region" placeholder="us-east-1" maxLength={64} /></label>
          <label>Key prefix (optional) <input name="prefix" maxLength={256} /></label>
          <label>Access key ID <input name="access_key_id" required maxLength={128} autoComplete="off" /></label>
          <label>Secret access key <input name="secret_access_key" type="password" required maxLength={256} autoComplete="new-password" /></label>
        </>
      )}
      {kind === "kafka" && (
        <>
          <label>Brokers, separated by commas <input name="brokers" required placeholder="broker.example.com:9093" /></label>
          <label>Topic <input name="topic" required maxLength={249} /></label>
          <label>SASL username (optional) <input name="sasl_username" maxLength={256} autoComplete="off" /></label>
          <label>SASL password (optional) <input name="sasl_password" type="password" maxLength={512} autoComplete="new-password" /></label>
          <label><input name="tls" type="checkbox" /> Connect with TLS</label>
        </>
      )}
      {kind !== "http" && <p className="muted">Credentials are stored encrypted and are never shown again. To change them, add a new endpoint.</p>}
      <label>Filters, separated by commas <input name="filters" placeholder="invoice.* (empty: every event type)" /></label>
      <label><input name="ordered" type="checkbox" /> Deliver in order (one at a time per ordering key)</label>
      <label>Transform, a JSON template (optional) <textarea name="transform" rows={4} spellCheck={false}
        placeholder={'{"id": {"$path": "customer.id"}}'} /></label>
      <button>Add endpoint</button>
    </form>
  );
}
