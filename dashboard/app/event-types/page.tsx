"use client";
// Event types and their optional JSON schema (FR-APP-02, FR-APP-03).
import { FormEvent, useState } from "react";
import Nav from "../nav";
import Empty from "../empty";
import { api } from "@/lib/api";
import { eventTypePatch, newEventType, showJson, type Json } from "@/lib/forms";
import { canWrite } from "@/lib/role";
import { act, useLoad } from "@/lib/useLoad";
import { useMe } from "@/lib/useMe";

type EventType = { name: string; description: string | null; archived_at: string | null; created_at: string; schema: Json | null };

export default function EventTypes() {
  const writer = canWrite(useMe()?.role);
  const { data, error, setError, reload } = useLoad(() => api<{ data: EventType[] }>("/event-types?limit=100&include_archived=true"));
  const [editing, setEditing] = useState<EventType | null>(null);
  const run = act(setError, reload);
  const create = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    run(async () => {
      await api("/event-types", "POST", newEventType(new FormData(form)));
      form.reset();
    });
  };
  const save = (e: FormEvent<HTMLFormElement>, current: EventType) => {
    e.preventDefault();
    const form = e.currentTarget;
    run(async () => {
      await api(`/event-types/${encodeURIComponent(current.name)}`, "PATCH", eventTypePatch(new FormData(form), current));
      setEditing(null);
    });
  };
  const archive = (name: string) => run(async () => {
    await api(`/event-types/${encodeURIComponent(name)}`, "DELETE");
    setEditing(null);
  });
  return (
    <>
      <Nav />
      <main>
        <div className="pagehead"><h1>Event types</h1></div>
        {error && <p className="error" role="alert">{error}</p>}
        {writer && !editing && (
          <form className="card stack" onSubmit={create}>
            <label>Name <input name="name" placeholder="invoice.paid" required maxLength={100} /></label>
            <label>Description (optional) <input name="description" maxLength={500} /></label>
            <label>JSON schema for the message data (optional) <textarea name="schema" rows={5} spellCheck={false} /></label>
            <button>Create event type</button>
            <p className="muted">Creating an archived name again restores it with these values.</p>
          </form>
        )}
        {writer && editing && (
          <form className="card stack" onSubmit={(e) => save(e, editing)} key={editing.name}>
            <h2>Edit <code>{editing.name}</code></h2>
            <label>Description <input name="description" maxLength={500} defaultValue={editing.description ?? ""} autoFocus /></label>
            <label>JSON schema (empty removes it) <textarea name="schema" rows={10} spellCheck={false}
              defaultValue={showJson(editing.schema)} /></label>
            <button>Save</button>{" "}
            <button type="button" className="secondary" onClick={() => setEditing(null)}>Cancel</button>
          </form>
        )}
        {data && data.data.length === 0 ? (
          <Empty icon="types" title="No Event Types" hint="Create an event type to describe the messages you send." />
        ) : (
        <table>
          <thead><tr><th>Name</th><th>Description</th><th>Schema</th><th>State</th>{writer && <th>Actions</th>}</tr></thead>
          <tbody>
            {data?.data.map((t) => (
              <tr key={t.name}>
                <td><code>{t.name}</code></td>
                <td>{t.description}</td>
                <td>{t.schema ? <details><summary>Show</summary><pre>{showJson(t.schema)}</pre></details> : "none"}</td>
                <td>{t.archived_at ? `archived ${new Date(t.archived_at).toLocaleString()}` : "active"}</td>
                {writer && (
                  <td>{!t.archived_at && (
                    <>
                      <button className="secondary" aria-label={`Edit ${t.name}`} onClick={() => setEditing(t)}>Edit</button>{" "}
                      <button className="danger" aria-label={`Archive ${t.name}`} onClick={() => archive(t.name)}>Archive</button>
                    </>
                  )}</td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
        )}
      </main>
    </>
  );
}
