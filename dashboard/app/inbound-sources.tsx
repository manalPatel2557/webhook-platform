"use client";
// Inbound sources of one application: each has its own ingest URL and checks the sender's
// signature (FR-INB-01, FR-INB-02).
import { FormEvent, useCallback, useState } from "react";
import ShownOnce from "./shown-once";
import { api } from "@/lib/api";
import { inboundSource } from "@/lib/forms";
import { act, useLoad } from "@/lib/useLoad";

type Source = {
  id: string; name: string; event_type: string; scheme: string; header_name: string | null;
  encoding: string | null; enabled: boolean; ingest_url: string;
};

export default function InboundSources({ app, writer }: { app: string; writer: boolean }) {
  const base = `/apps/${app}/inbound-sources`;
  const { data, error, setError, reload } = useLoad(() => api<{ data: Source[] }>(`${base}?limit=100`), [base]);
  const [editing, setEditing] = useState<Source | null>(null);
  const [created, setCreated] = useState(0); // a new key empties the create form, secret included
  const [secret, setSecret] = useState("");
  const clear = useCallback(() => setSecret(""), []);
  const run = act(setError, reload);
  const create = (form: FormData) => run(async () => {
    setSecret((await api<{ secret: string }>(base, "POST", inboundSource(form))).secret);
    setCreated((n) => n + 1);
  });
  const save = (form: FormData, source: Source) => run(async () => {
    await api(`${base}/${source.id}`, "PATCH", inboundSource(form, source));
    setEditing(null);
  });
  const remove = (source: Source) => {
    if (!confirm(`Delete the inbound source "${source.name}"? Its URL stops working.`)) return;
    run(async () => {
      await api(`${base}/${source.id}`, "DELETE");
      setEditing(null);
    });
  };
  return (
    <>
      <h2>Inbound sources</h2>
      <p className="muted">A third party posts its webhooks to the ingest URL; a verified request becomes a message of the source&apos;s event type.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {secret && <ShownOnce key={secret} label="Verification secret." value={secret} clear={clear} />}
      {writer && !editing && <SourceForm key={`new-${created}`} onSave={create} />}
      {writer && editing && <SourceForm key={editing.id} source={editing} onSave={(form) => save(form, editing)} onCancel={() => setEditing(null)} />}
      <table>
        <thead><tr><th>Name</th><th>Event type</th><th>Verification</th><th>Ingest URL</th><th>State</th>{writer && <th>Actions</th>}</tr></thead>
        <tbody>
          {data?.data.map((s) => (
            <tr key={s.id}>
              <td>{s.name}</td>
              <td><code>{s.event_type}</code></td>
              <td>{s.scheme}{s.header_name && ` (${s.header_name}, ${s.encoding})`}</td>
              <td><code>{new URL(s.ingest_url, window.location.origin).href}</code></td>
              <td>{s.enabled ? "enabled" : "disabled"}</td>
              {writer && (
                <td>
                  <button className="secondary" aria-label={`${s.enabled ? "Disable" : "Enable"} ${s.name}`}
                    onClick={() => run(() => api(`${base}/${s.id}`, "PATCH", { enabled: !s.enabled }))}>{s.enabled ? "Disable" : "Enable"}</button>{" "}
                  <button className="secondary" aria-label={`Edit ${s.name}`} onClick={() => setEditing(s)}>Edit</button>{" "}
                  <button className="danger" aria-label={`Delete ${s.name}`} onClick={() => remove(s)}>Delete</button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function SourceForm({ source, onSave, onCancel }:
  { source?: Source; onSave: (form: FormData) => void; onCancel?: () => void }) {
  const [scheme, setScheme] = useState(source?.scheme ?? "standard_v1");
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    onSave(new FormData(e.currentTarget));
  };
  return (
    <form className="card stack" onSubmit={submit}>
      {source && <h3>Edit {source.name}</h3>}
      <label>Name <input name="name" required maxLength={100} defaultValue={source?.name} /></label>
      <label>Event type (must exist) <input name="event_type" required maxLength={100} placeholder="invoice.paid" defaultValue={source?.event_type} /></label>
      <label>Sender verification
        <select name="scheme" value={scheme} onChange={(e) => setScheme(e.target.value)}>
          <option value="standard_v1">Standard Webhooks v1</option>
          <option value="hmac_sha256">HMAC-SHA256 of the body</option>
        </select>
      </label>
      {scheme === "hmac_sha256" && (
        <>
          <label>Signature header <input name="header_name" required placeholder="x-signature" defaultValue={source?.header_name ?? ""} /></label>
          <label>Signature encoding
            <select name="encoding" defaultValue={source?.encoding ?? "hex"}>
              <option>hex</option>
              <option>base64</option>
            </select>
          </label>
        </>
      )}
      <label>{source ? "New secret (empty keeps the current one)" : "Secret from the sender (empty: we make one)"}{" "}
        <input name="secret" type="password" maxLength={512} autoComplete="new-password" /></label>
      <button>{source ? "Save" : "Add inbound source"}</button>{" "}
      {onCancel && <button type="button" className="secondary" onClick={onCancel}>Cancel</button>}
    </form>
  );
}
