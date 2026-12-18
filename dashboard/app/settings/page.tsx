"use client";
// The tenant's plan and payload encryption (FR-BIL-02, FR-SEC-05). Owner only; the API
// refuses a change by anyone else. Deleting a tenant stays API-only (CR-25).
import Nav from "../nav";
import { api } from "@/lib/api";
import { act, useLoad } from "@/lib/useLoad";
import { useMe } from "@/lib/useMe";

type Tenant = {
  id: string; name: string; encrypt_payloads: boolean; plan: string;
  monthly_message_limit: number | null; application_limit: number | null; endpoint_limit: number | null;
};

const limit = (n: number | null) => (n === null ? "no limit" : n.toLocaleString());

export default function Settings() {
  const me = useMe();
  return (
    <>
      <Nav />
      <main>
        <h1>Tenant settings</h1>
        {!me && <p className="muted">Loading…</p>}
        {me && me.role !== "owner" && <p className="error" role="alert">Only the tenant owner can open its settings.</p>}
        {me?.role === "owner" && <TenantSettings />}
      </main>
    </>
  );
}

function TenantSettings() {
  const { data, error, setError, reload } = useLoad(() => api<Tenant>("/tenant"));
  const run = act(setError, reload);
  return (
    <>
      {error && <p className="error" role="alert">{error}</p>}
      {data && (
        <>
          <div className="card">
            <p><strong>{data.name}</strong> <code>{data.id}</code></p>
            <p>Plan: <strong>{data.plan}</strong></p>
            <p>Messages per month: {limit(data.monthly_message_limit)} · Applications: {limit(data.application_limit)} · Endpoints: {limit(data.endpoint_limit)}</p>
          </div>
          <h2>Payload encryption</h2>
          <div className="card">
            <p>Message bodies are stored {data.encrypt_payloads ? "encrypted" : "without encryption"}.</p>
            <p className="muted">A change applies to messages sent after it. Messages already stored stay as they are.</p>
            <button className={data.encrypt_payloads ? "danger" : undefined}
              onClick={() => run(() => api("/tenant", "PATCH", { encrypt_payloads: !data.encrypt_payloads }))}>
              {data.encrypt_payloads ? "Turn encryption off" : "Turn encryption on"}
            </button>
          </div>
        </>
      )}
    </>
  );
}
