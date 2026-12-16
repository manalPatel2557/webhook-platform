"use client";
// One endpoint: state, limits, secrets (reveal, rotate, v1/v2a), live attempts and bulk
// replay. Used by the dashboard (through /api/proxy) and the customer portal (cookie and CSRF
// token): `call`. `stream` is the Server-Sent Events URL of its attempts (FR-LOG-05).
import { FormEvent, useEffect, useState } from "react";
import { act, useLoad } from "@/lib/useLoad";

type Call = <T>(path: string, method?: string, body?: unknown) => Promise<T>;
type Endpoint = {
  id: string; url: string; enabled: boolean; disabled_reason: string | null; filters: string[];
  signing: { version: number; scheme: string; valid_until: string | null }[]; throttled_until: string | null;
  max_in_flight: number; rate_limit: number | null;
};
type Secret = { version: number; scheme: string; secret: string | null; public_key: string | null; valid_until: string | null };
type Attempt = { id: string; message_id: string; attempt_number: number; started_at: string; status_code: number | null; error_class: string | null; latency_ms: number | null };
type Task = { id: string; status: string; replayed: number };

function merged(live: Attempt[], loaded: Attempt[]): Attempt[] {
  const byId = new Map(loaded.map((a) => [a.id, a]));
  for (const a of live) byId.set(a.id, a);
  return [...byId.values()].sort((a, b) => b.started_at.localeCompare(a.started_at)).slice(0, 50);
}

export default function EndpointView({ app, endpoint, call, stream }:
  { app: string; endpoint: string; call: Call; stream?: string }) {
  const base = `/apps/${app}/endpoints/${endpoint}`;
  const ep = useLoad(() => call<Endpoint>(base), [base]);
  const attempts = useLoad(() => call<{ data: Attempt[] }>(`${base}/attempts?limit=50`), [base]);
  const [secrets, setSecrets] = useState<Secret[] | null>(null);
  const [task, setTask] = useState<Task | null>(null);
  const [live, setLive] = useState<Attempt[]>([]);
  useEffect(() => {
    if (!stream) return;
    const source = new EventSource(stream); // reconnects by itself when the server closes it
    source.onmessage = (e) => {
      const a = JSON.parse(e.data) as Attempt;
      setLive((old) => [a, ...old.filter((x) => x.id !== a.id)].slice(0, 50));
    };
    return () => source.close();
  }, [stream]);
  const limits = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const rate = String(f.get("rate_limit"));
    run(() => call(base, "PATCH", { max_in_flight: Number(f.get("max_in_flight")), rate_limit: rate ? Number(rate) : null }));
  };
  const run = act(ep.setError, () => { ep.reload(); attempts.reload(); });
  const replay = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const since = new Date(String(new FormData(e.currentTarget).get("since"))).toISOString();
    run(async () => setTask(await call<Task>(`${base}/replay`, "POST", { since })));
  };
  const show = (s: Secret) => s.secret ?? s.public_key;
  return (
    <>
      <h1>Endpoint <code>{endpoint}</code></h1>
      {ep.error && <p className="error" role="alert">{ep.error}</p>}
      {ep.data && (
        <div className="card">
          <p><strong>{ep.data.url}</strong></p>
          <p>Filters: {ep.data.filters.join(", ")}</p>
          <p>State: {ep.data.enabled ? "enabled" : `disabled (${ep.data.disabled_reason})`}
            {ep.data.throttled_until && ` · paused by the receiver until ${new Date(ep.data.throttled_until).toLocaleString()}`}</p>
          {ep.data.enabled
            ? <button className="danger" onClick={() => run(() => call(`${base}/disable`, "POST"))}>Disable</button>
            : <button onClick={() => run(() => call(`${base}/enable`, "POST"))}>Enable</button>}
          <form className="inline" onSubmit={limits} key={`${ep.data.max_in_flight}-${ep.data.rate_limit}`}>
            <label>Concurrent requests <input name="max_in_flight" type="number" min={1} max={100}
              defaultValue={ep.data.max_in_flight} required /></label>
            <label>Deliveries per second <input name="rate_limit" type="number" min={1} max={1000}
              defaultValue={ep.data.rate_limit ?? ""} placeholder="no limit" /></label>
            <button>Save limits</button>
          </form>
        </div>
      )}

      <h2>Signing secrets</h2>
      <div className="card">
        <p className="muted">Versions: {ep.data?.signing.map((s) => `v${s.version} (${s.scheme})`).join(", ")}.
          Rotating keeps the old secret valid for 24 hours. A v2a key signs with ed25519; only its public key is shown.</p>
        <button onClick={() => run(async () => setSecrets((await call<{ data: Secret[] }>(`${base}/secret`)).data))}>Reveal</button>{" "}
        <button className="secondary" onClick={() => run(async () => setSecrets([await call<Secret>(`${base}/secret/rotate`, "POST", { scheme: "v1" })]))}>Rotate (v1 HMAC)</button>{" "}
        <button className="secondary" onClick={() => run(async () => setSecrets([await call<Secret>(`${base}/secret/rotate`, "POST", { scheme: "v2a" })]))}>Rotate to v2a (ed25519)</button>
        {secrets?.map((s) => (
          <p key={s.version} className="secret mono">
            v{s.version} {s.scheme}{s.valid_until ? ` (until ${new Date(s.valid_until).toLocaleString()})` : ""}: {show(s)}
          </p>
        ))}
      </div>

      <h2>Replay failed messages</h2>
      <form className="inline" onSubmit={replay}>
        <label>Since <input name="since" type="datetime-local" required /></label>
        <button>Replay dead and cancelled</button>
        {task && <span className="muted">Task <code>{task.id}</code>: {task.status}
          <button type="button" className="secondary" onClick={async () => setTask(await call<Task>(`/replay-tasks/${task.id}`))}>Refresh</button>
        </span>}
      </form>

      <h2>Attempts {stream && <span className="muted">(live)</span>}</h2>
      <table>
        <thead><tr><th>Message</th><th>#</th><th>Started</th><th>Status</th><th>Error</th><th>Latency</th></tr></thead>
        <tbody>
          {merged(live, attempts.data?.data ?? []).map((a) => (
            <tr key={a.id}>
              <td><code>{a.message_id}</code></td><td>{a.attempt_number}</td>
              <td>{new Date(a.started_at).toLocaleString()}</td><td>{a.status_code ?? "—"}</td>
              <td>{a.error_class ?? ""}</td><td>{a.latency_ms != null ? `${a.latency_ms} ms` : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
