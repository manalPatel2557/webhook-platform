"use client";
// The customer portal (FR-POR-02): one application's endpoints, secrets, logs and replay,
// with the portal session cookie set by /portal/redeem. Writes echo the CSRF token.
import { FormEvent, useEffect, useState } from "react";
import EndpointView from "../endpoint-view";
import { portal } from "@/lib/api";
import { act, useLoad } from "@/lib/useLoad";

type Endpoint = { id: string; url: string; enabled: boolean };
type Notice = { endpoint_id: string; disabled: boolean; dead_jobs: number; last_at: string };

export default function Portal() {
  const [app, setApp] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    portal<{ application_id: string }>("/portal/session").then(
      (s) => setApp(s.application_id),
      () => setError("This portal link has expired. Ask for a new one."),
    );
  }, []);
  const endpoints = useLoad(() => (app ? portal<{ data: Endpoint[] }>(`/apps/${app}/endpoints?limit=100`) : Promise.resolve(null)), [app]);
  const notices = useLoad(() => (app ? portal<{ data: Notice[] }>("/portal/notices") : Promise.resolve(null)), [app]);
  const run = act(endpoints.setError, endpoints.reload);
  const create = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    run(() => portal(`/apps/${app}/endpoints`, "POST", { url: f.url, filters: ["*"] }));
  };
  if (error) return <main><p className="error" role="alert">{error}</p></main>;
  if (!app) return <main><p className="muted">Loading…</p></main>;
  return (
    <main>
      <h1>Webhook settings</h1>
      {notices.data && notices.data.data.length > 0 && (
        <div className="card">
          <h2>Notices</h2>
          {notices.data.data.map((n) => (
            <p key={`${n.endpoint_id}${n.last_at}`}>
              Endpoint <code>{n.endpoint_id}</code>: {n.disabled ? "disabled after 410 Gone. " : ""}
              {n.dead_jobs ? `${n.dead_jobs} message(s) failed every retry. ` : ""}
              <span className="muted">{new Date(n.last_at).toLocaleString()}</span>
            </p>
          ))}
        </div>
      )}
      {open ? (
        <>
          <button className="secondary" onClick={() => setOpen(null)}>← All endpoints</button>
          <EndpointView app={app} endpoint={open} call={portal}
            stream={`/v1/apps/${app}/endpoints/${open}/attempts/stream`} />
        </>
      ) : (
        <>
          <form className="inline-form" onSubmit={create}>
            <input name="url" type="url" placeholder="https://example.com/webhooks" required size={40} />
            <button>Add endpoint</button>
          </form>
          {endpoints.error && <p className="error" role="alert">{endpoints.error}</p>}
          <table>
            <thead><tr><th>URL</th><th>State</th></tr></thead>
            <tbody>
              {endpoints.data?.data.map((e) => (
                <tr key={e.id}>
                  <td><a href="#" onClick={(ev) => { ev.preventDefault(); setOpen(e.id); }}>{e.url}</a></td>
                  <td>{e.enabled ? "enabled" : "disabled"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </main>
  );
}
