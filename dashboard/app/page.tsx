"use client";
import { FormEvent } from "react";
import Nav from "./nav";
import Empty from "./empty";
import { api } from "@/lib/api";
import { act, useLoad } from "@/lib/useLoad";

type App = { id: string; name: string; external_id: string | null; created_at: string };

export default function Apps() {
  const { data, error, setError, reload } = useLoad(() => api<{ data: App[] }>("/apps?limit=100"));
  const run = act(setError, reload);
  const create = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    run(() => api("/apps", "POST", { name: f.name, external_id: f.external_id || null }));
    e.currentTarget.reset();
  };
  return (
    <>
      <Nav />
      <main>
        <div className="pagehead">
          <h1>Applications</h1>
          <form className="inline-form" onSubmit={create}>
            <input name="name" placeholder="Name" required maxLength={100} />
            <input name="external_id" placeholder="External ID (optional)" />
            <button>Create application</button>
          </form>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {data && data.data.length === 0 ? (
          <Empty icon="apps" title="No Applications" hint="Add an application to get started." />
        ) : (
        <table>
          <thead><tr><th>Name</th><th>ID</th><th>External ID</th><th>Created</th></tr></thead>
          <tbody>
            {data?.data.map((a) => (
              <tr key={a.id}>
                <td><a href={`/apps/${a.id}`}>{a.name}</a></td>
                <td><code>{a.id}</code></td>
                <td>{a.external_id}</td>
                <td>{new Date(a.created_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
        )}
      </main>
    </>
  );
}
