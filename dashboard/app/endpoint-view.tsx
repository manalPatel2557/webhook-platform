"use client";
// One endpoint: state, limits, secrets (reveal, rotate, v1/v2a), live attempts and bulk
// replay. Used by the dashboard (through /api/proxy) and the customer portal (cookie and CSRF
// token): `call`. `stream` is the Server-Sent Events URL of its attempts (FR-LOG-05).
// `writer` is false for a viewer, who sees no controls; a portal session may write.
// `pollTasks` is off in the portal: the API refuses it /v1/replay-tasks, which names no application.
import { FormEvent, useEffect, useState } from "react";
import type { ApiError } from "@/lib/api";
import { endpointPatch, showJson, type Json } from "@/lib/forms";
import { isOpen, POLL_MS } from "@/lib/replay";
import { act, useLoad } from "@/lib/useLoad";

type Call = <T>(path: string, method?: string, body?: unknown) => Promise<T>;
type Endpoint = {
  id: string; kind: string; url: string; enabled: boolean; disabled_reason: string | null; filters: string[];
  signing: { version: number; scheme: string; valid_until: string | null }[]; throttled_until: string | null;
  max_in_flight: number; rate_limit: number | null; ordered: boolean; transform: Json | null;
};
type Secret = { version: number; scheme: string; secret: string | null; public_key: string | null; valid_until: string | null };
type Attempt = { id: string; message_id: string; attempt_number: number; started_at: string; status_code: number | null; error_class: string | null; latency_ms: number | null };
type Task = { id: string; status: string; replayed: number };

function merged(live: Attempt[], loaded: Attempt[]): Attempt[] {
  const byId = new Map(loaded.map((a) => [a.id, a]));
  for (const a of live) byId.set(a.id, a);
  return [...byId.values()].sort((a, b) => b.started_at.localeCompare(a.started_at)).slice(0, 50);
}

export default function EndpointView({ app, endpoint, call, stream, writer = true, pollTasks = false }:
  { app: string; endpoint: string; call: Call; stream?: string; writer?: boolean; pollTasks?: boolean }) {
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
  const { setError } = ep;
  useEffect(() => { // FR-LOG-04: ask every 2 s until the task ends; leaving the page stops it
    if (!pollTasks || !task || !isOpen(task.status)) return;
    let stopped = false;
    const timer = setTimeout(() => call<Task>(`/replay-tasks/${task.id}`).then(
      (next) => { if (!stopped) setTask(next); },
      (err: ApiError) => { if (!stopped) setError(err.message); }, // Refresh starts it again
    ), POLL_MS);
    return () => { stopped = true; clearTimeout(timer); };
  }, [task, pollTasks, call, setError]);
  const refresh = async (id: string) => {
    setError("");
    await call<Task>(`/replay-tasks/${id}`).then(setTask, (err: ApiError) => setError(err.message));
  };
  const limits = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const rate = String(f.get("rate_limit"));
    run(() => call(base, "PATCH", { max_in_flight: Number(f.get("max_in_flight")), rate_limit: rate ? Number(rate) : null }));
  };
  const edit = (e: FormEvent<HTMLFormElement>, current: Endpoint) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    run(() => call(base, "PATCH", endpointPatch(form, current)));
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
          <p>Kind: {ep.data.kind} · {ep.data.ordered ? "delivered in order" : "no fixed order"}</p>
          <p>Filters: {ep.data.filters.join(", ")}</p>
          <p>State: {ep.data.enabled ? "enabled" : `disabled (${ep.data.disabled_reason})`}
            {ep.data.throttled_until && ` · paused by the receiver until ${new Date(ep.data.throttled_until).toLocaleString()}`}</p>
          {writer && (ep.data.enabled
            ? <button className="danger" onClick={() => run(() => call(`${base}/disable`, "POST"))}>Disable</button>
            : <button onClick={() => run(() => call(`${base}/enable`, "POST"))}>Enable</button>)}
          {writer && <form className="inline-form" onSubmit={limits} key={`${ep.data.max_in_flight}-${ep.data.rate_limit}`}>
            <label>Concurrent requests <input name="max_in_flight" type="number" min={1} max={100}
              defaultValue={ep.data.max_in_flight} required /></label>
            <label>Deliveries per second <input name="rate_limit" type="number" min={1} max={1000}
              defaultValue={ep.data.rate_limit ?? ""} placeholder="no limit" /></label>
            <button>Save limits</button>
          </form>}
          {!writer && ep.data.transform && <><p>Transform:</p><pre>{showJson(ep.data.transform)}</pre></>}
        </div>
      )}

      {writer && ep.data && <EditForm key={JSON.stringify([ep.data.url, ep.data.filters, ep.data.ordered, ep.data.transform])}
        endpoint={ep.data} onSubmit={edit} />}

      <h2>Signing secrets</h2>
      <div className="card">
        <p className="muted">Versions: {ep.data?.signing.map((s) => `v${s.version} (${s.scheme})`).join(", ")}.
          Rotating keeps the old secret valid for 24 hours. A v2a key signs with ed25519; only its public key is shown.</p>
        {writer && <>
        <button onClick={() => run(async () => setSecrets((await call<{ data: Secret[] }>(`${base}/secret`)).data))}>Reveal</button>{" "}
        <button className="secondary" onClick={() => run(async () => setSecrets([await call<Secret>(`${base}/secret/rotate`, "POST", { scheme: "v1" })]))}>Rotate (v1 HMAC)</button>{" "}
        <button className="secondary" onClick={() => run(async () => setSecrets([await call<Secret>(`${base}/secret/rotate`, "POST", { scheme: "v2a" })]))}>Rotate to v2a (ed25519)</button>
        </>}
        {secrets?.map((s) => (
          <p key={s.version} className="secret mono">
            v{s.version} {s.scheme}{s.valid_until ? ` (until ${new Date(s.valid_until).toLocaleString()})` : ""}: {show(s)}
          </p>
        ))}
      </div>

      {writer && <>
      <h2>Replay failed messages</h2>
      <form className="inline-form" onSubmit={replay}>
        <label>Since <input name="since" type="datetime-local" required /></label>
        <button>Replay dead and cancelled</button>
        {task && <span className="muted" role="status">Task <code>{task.id}</code>: {task.status}, {task.replayed} replayed</span>}
        {task && pollTasks && isOpen(task.status) &&
          <button type="button" className="secondary" onClick={() => refresh(task.id)}>Refresh</button>}
      </form>
      </>}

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

/** Change what the API lets change; a kind and its destination settings are fixed. */
function EditForm({ endpoint, onSubmit }:
  { endpoint: Endpoint; onSubmit: (e: FormEvent<HTMLFormElement>, current: Endpoint) => void }) {
  return (
    <form className="card stack" onSubmit={(e) => onSubmit(e, endpoint)}>
      <h2>Edit</h2>
      {endpoint.kind !== "kafka" && (
        <label>URL <input name="url" type="url" required maxLength={2048} defaultValue={endpoint.url} /></label>
      )}
      <label>Filters, separated by commas <input name="filters" required defaultValue={endpoint.filters.join(", ")} /></label>
      <label><input name="ordered" type="checkbox" defaultChecked={endpoint.ordered} /> Deliver in order (one at a time per ordering key)</label>
      <label>Transform, a JSON template (empty removes it) <textarea name="transform" rows={6} spellCheck={false}
        defaultValue={showJson(endpoint.transform)} /></label>
      {endpoint.kind !== "http" && <p className="muted">The {endpoint.kind} settings and credentials cannot be shown or changed. To change them, add a new endpoint.</p>}
      <button>Save</button>
    </form>
  );
}
