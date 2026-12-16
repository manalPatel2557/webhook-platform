"use client";
import { FormEvent, use, useState } from "react";
import Nav from "../../nav";
import { api } from "@/lib/api";
import { act, useLoad } from "@/lib/useLoad";

type Endpoint = { id: string; url: string; enabled: boolean; filters: string[]; disabled_reason: string | null };
type Message = { id: string; event_type: string; created_at: string; status: string; body_size: number };

export default function AppPage({ params }: { params: Promise<{ app: string }> }) {
  const { app } = use(params);
  const endpoints = useLoad(() => api<{ data: Endpoint[] }>(`/apps/${app}/endpoints?limit=100`), [app]);
  const messages = useLoad(() => api<{ data: Message[] }>(`/apps/${app}/messages?limit=50`), [app]);
  const [link, setLink] = useState("");
  const run = act(endpoints.setError, () => { endpoints.reload(); messages.reload(); });
  const create = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    const filters = f.filters.split(",").map((s) => s.trim()).filter(Boolean);
    run(() => api(`/apps/${app}/endpoints`, "POST", { url: f.url, filters: filters.length ? filters : ["*"] }));
  };
  return (
    <>
      <Nav />
      <main>
        <h1>Application <code>{app}</code></h1>
        <h2>Endpoints</h2>
        <form className="inline" onSubmit={create}>
          <input name="url" type="url" placeholder="https://example.com/webhooks" required size={40} />
          <input name="filters" placeholder="Filters, e.g. invoice.* (default *)" />
          <button>Add endpoint</button>
        </form>
        {endpoints.error && <p className="error" role="alert">{endpoints.error}</p>}
        <table>
          <thead><tr><th>URL</th><th>Filters</th><th>State</th></tr></thead>
          <tbody>
            {endpoints.data?.data.map((e) => (
              <tr key={e.id}>
                <td><a href={`/apps/${app}/endpoints/${e.id}`}>{e.url}</a></td>
                <td>{e.filters.join(", ")}</td>
                <td>{e.enabled ? "enabled" : `disabled (${e.disabled_reason})`}</td>
              </tr>
            ))}
          </tbody>
        </table>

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

        <h2>Recent messages</h2>
        <table>
          <thead><tr><th>ID</th><th>Event type</th><th>Status</th><th>Size</th><th>Created</th></tr></thead>
          <tbody>
            {messages.data?.data.map((m) => (
              <tr key={m.id}>
                <td><code>{m.id}</code></td><td>{m.event_type}</td><td>{m.status}</td>
                <td>{m.body_size} B</td><td>{new Date(m.created_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </main>
    </>
  );
}
