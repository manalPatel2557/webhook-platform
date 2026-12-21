"use client";
import { FormEvent, useState } from "react";
import Nav from "../nav";
import Empty from "../empty";
import { api } from "@/lib/api";
import { act, useLoad } from "@/lib/useLoad";

const SCOPES = ["applications:read", "applications:write", "event_types:read", "event_types:write",
  "endpoints:read", "endpoints:write", "secrets:reveal", "messages:read", "messages:write", "replay:write", "portal:write"];
type Key = { id: string; name: string; scopes: string[]; created_at: string; last_used_at: string | null; revoked_at: string | null };

export default function Keys() {
  const { data, error, setError, reload } = useLoad(() => api<{ data: Key[] }>("/api-keys?limit=100"));
  const [shown, setShown] = useState("");
  const run = act(setError, reload);
  const create = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    run(async () => setShown((await api<{ key: string }>("/api-keys", "POST", { name: f.get("name"), scopes: f.getAll("scopes") })).key));
  };
  return (
    <>
      <Nav />
      <main>
        <div className="pagehead"><h1>API keys</h1></div>
        <form className="card" onSubmit={create}>
          <input name="name" placeholder="Name" required maxLength={100} />
          <p>{SCOPES.map((s) => <label key={s} style={{ marginRight: 12 }}><input type="checkbox" name="scopes" value={s} /> {s}</label>)}</p>
          <button>Create key</button>
          {shown && <p className="secret mono">Copy it now; it is not shown again: {shown}</p>}
        </form>
        {error && <p className="error" role="alert">{error}</p>}
        {data && data.data.length === 0 ? (
          <Empty icon="keys" title="No API Keys" hint="Create a key to call the API from your own code." />
        ) : (
        <table>
          <thead><tr><th>Name</th><th>Scopes</th><th>Last used</th><th /></tr></thead>
          <tbody>
            {data?.data.map((k) => (
              <tr key={k.id}>
                <td>{k.name}<br /><code>{k.id}</code></td>
                <td>{k.scopes.join(", ")}</td>
                <td>{k.last_used_at ? new Date(k.last_used_at).toLocaleString() : "never"}</td>
                <td>{k.revoked_at ? "revoked" : <button className="danger" onClick={() => run(() => api(`/api-keys/${k.id}`, "DELETE"))}>Revoke</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        )}
      </main>
    </>
  );
}
