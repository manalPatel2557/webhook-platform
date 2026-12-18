"use client";
// One message: body, deliveries, attempts and replay (FR-LOG-01, FR-LOG-03).
import { use, useState } from "react";
import Nav from "../../../../nav";
import { api } from "@/lib/api";
import { replayResult } from "@/lib/replay";
import { canWrite } from "@/lib/role";
import { act, useLoad } from "@/lib/useLoad";
import { useMe } from "@/lib/useMe";

type Delivery = { endpoint_id: string; job_id: string; status: string; attempt_count: number; next_attempt_at: string | null; last_error_class: string | null };
type Message = { id: string; event_type: string; created_at: string; body_size: number; status: string; deliveries: Delivery[]; body: unknown };
type Attempt = {
  id: string; endpoint_id: string; attempt_number: number; started_at: string; status_code: number | null;
  latency_ms: number | null; error_class: string | null;
};

export default function MessagePage({ params }: { params: Promise<{ app: string; message: string }> }) {
  const { app, message } = use(params);
  const base = `/apps/${app}/messages/${message}`;
  const writer = canWrite(useMe()?.role);
  const detail = useLoad(() => api<Message>(base), [base]);
  const attempts = useLoad(() => api<{ data: Attempt[] }>(`${base}/attempts?limit=100`), [base]);
  const [result, setResult] = useState("");
  const run = act(detail.setError, () => { detail.reload(); attempts.reload(); });
  const replay = (endpoint_id?: string) => {
    setResult("");
    run(async () => {
      const body = endpoint_id ? { endpoint_id } : undefined;
      setResult(replayResult((await api<{ data: unknown[] }>(`${base}/replay`, "POST", body)).data.length));
    });
  };
  const m = detail.data;
  // a replay adds a job, so an endpoint can have several rows: one replay button per endpoint
  const endpoints = [...new Set(m?.deliveries.map((d) => d.endpoint_id))];
  return (
    <>
      <Nav />
      <main>
        <p><a href={`/apps/${app}`}>← Application</a></p>
        <h1>Message <code>{message}</code></h1>
        {detail.error && <p className="error" role="alert">{detail.error}</p>}
        {m && (
          <>
            <div className="card">
              <p>Event type: <code>{m.event_type}</code> · Status: {m.status} · {m.body_size} B · {new Date(m.created_at).toLocaleString()}</p>
              <details>
                <summary>Body</summary>
                <pre>{JSON.stringify(m.body, null, 2)}</pre>
                <p className="muted">Formatted for reading: very large numbers may look rounded. Receivers get the stored bytes.</p>
              </details>
            </div>

            <h2>Deliveries</h2>
            <table>
              <thead><tr><th>Endpoint</th><th>Job</th><th>Status</th><th>Attempts</th><th>Next attempt</th><th>Last error</th></tr></thead>
              <tbody>
                {m.deliveries.map((d) => (
                  <tr key={d.job_id}>
                    <td><a href={`/apps/${app}/endpoints/${d.endpoint_id}`}><code>{d.endpoint_id}</code></a></td>
                    <td><code>{d.job_id}</code></td><td>{d.status}</td><td>{d.attempt_count}</td>
                    <td>{d.next_attempt_at ? new Date(d.next_attempt_at).toLocaleString() : "—"}</td>
                    <td>{d.last_error_class ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            {writer && endpoints.length > 0 && (
              <>
                <h2>Replay</h2>
                <div className="card">
                  <p className="muted">Sends the same message again, with the same ID, to endpoints that received it before.</p>
                  <button onClick={() => replay()}>Replay to every enabled endpoint</button>
                  {endpoints.length > 1 && endpoints.map((id) => (
                    <p key={id}><button className="secondary" onClick={() => replay(id)}>Replay to <code>{id}</code></button></p>
                  ))}
                </div>
              </>
            )}
            <p role="status">{result}</p>
          </>
        )}

        <h2>Attempts</h2>
        {attempts.error && <p className="error" role="alert">{attempts.error}</p>}
        <table>
          <thead><tr><th>Endpoint</th><th>#</th><th>Started</th><th>Status</th><th>Error</th><th>Latency</th></tr></thead>
          <tbody>
            {attempts.data?.data.map((a) => (
              <tr key={a.id}>
                <td><code>{a.endpoint_id}</code></td><td>{a.attempt_number}</td>
                <td>{new Date(a.started_at).toLocaleString()}</td><td>{a.status_code ?? "—"}</td>
                <td>{a.error_class ?? ""}</td><td>{a.latency_ms != null ? `${a.latency_ms} ms` : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </main>
    </>
  );
}
