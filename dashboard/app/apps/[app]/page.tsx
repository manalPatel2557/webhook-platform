"use client";
import { use, useState } from "react";
import EndpointForm from "../../endpoint-form";
import InboundSources from "../../inbound-sources";
import Nav from "../../nav";
import { api } from "@/lib/api";
import { canWrite } from "@/lib/role";
import { act, useLoad } from "@/lib/useLoad";
import { useMe } from "@/lib/useMe";

type Endpoint = { id: string; kind: string; url: string; enabled: boolean; filters: string[]; disabled_reason: string | null };
type Message = { id: string; event_type: string; created_at: string; status: string; body_size: number };

export default function AppPage({ params }: { params: Promise<{ app: string }> }) {
  const { app } = use(params);
  const writer = canWrite(useMe()?.role);
  const endpoints = useLoad(() => api<{ data: Endpoint[] }>(`/apps/${app}/endpoints?limit=100`), [app]);
  const messages = useLoad(() => api<{ data: Message[] }>(`/apps/${app}/messages?limit=50`), [app]);
  const [link, setLink] = useState("");
  const run = act(endpoints.setError, () => { endpoints.reload(); messages.reload(); });
  return (
    <>
      <Nav />
      <main>
        <h1>Application <code>{app}</code></h1>
        <h2>Endpoints</h2>
        {writer && <EndpointForm run={run} create={(body) => api(`/apps/${app}/endpoints`, "POST", body)} />}
        {endpoints.error && <p className="error" role="alert">{endpoints.error}</p>}
        <table>
          <thead><tr><th>URL</th><th>Kind</th><th>Filters</th><th>State</th></tr></thead>
          <tbody>
            {endpoints.data?.data.map((e) => (
              <tr key={e.id}>
                <td><a href={`/apps/${app}/endpoints/${e.id}`}>{e.url}</a></td>
                <td>{e.kind}</td>
                <td>{e.filters.join(", ")}</td>
                <td>{e.enabled ? "enabled" : `disabled (${e.disabled_reason})`}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <InboundSources app={app} writer={writer} />

        {writer && <>
        <h2>Customer portal</h2>
        <div className="card">
          <p className="muted">A link is valid for 10 minutes and works once. Give it only to this application&apos;s customer.</p>
          <button onClick={() => run(async () => setLink((await api<{ url: string }>(`/apps/${app}/portal-links`, "POST")).url))}>
            Create portal link
          </button>{" "}
          <button className="danger" onClick={() => run(() => api(`/apps/${app}/portal-sessions`, "DELETE"))}>
            End all portal sessions
          </button>
          {link && <p className="secret mono">{link}</p>}
        </div>
        </>}

        <h2>Recent messages</h2>
        <table>
          <thead><tr><th>ID</th><th>Event type</th><th>Status</th><th>Size</th><th>Created</th></tr></thead>
          <tbody>
            {messages.data?.data.map((m) => (
              <tr key={m.id}>
                <td><a href={`/apps/${app}/messages/${m.id}`}><code>{m.id}</code></a></td><td>{m.event_type}</td><td>{m.status}</td>
                <td>{m.body_size} B</td><td>{new Date(m.created_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </main>
    </>
  );
}
