"use client";
import { useState } from "react";
import Nav from "../nav";
import Empty from "../empty";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

type Event = { id: number; occurred_at: string; actor_type: string; actor_id: string | null; action: string; target_type: string | null; target_id: string | null; hash: string | null };
type Page = { data: Event[]; next_before: number | null };

export default function Audit() {
  const [before, setBefore] = useState<number | null>(null);
  const { data, error } = useLoad(() => api<Page>(`/audit-events?limit=50${before ? `&before=${before}` : ""}`), [before]);
  return (
    <>
      <Nav />
      <main>
        <div className="pagehead"><h1>Audit log</h1></div>
        <p className="muted">Every event links to the one before it by its hash (one chain per tenant).</p>
        {error && <p className="error" role="alert">{error}</p>}
        {data && data.data.length === 0 ? (
          <Empty icon="audit" title="No Audit Events" hint="Changes made in this tenant will be listed here." />
        ) : (
        <table>
          <thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Target</th><th>Hash</th></tr></thead>
          <tbody>
            {data?.data.map((e) => (
              <tr key={e.id}>
                <td>{new Date(e.occurred_at).toLocaleString()}</td>
                <td>{e.actor_type} <code>{e.actor_id}</code></td>
                <td>{e.action}</td>
                <td>{e.target_type} <code>{e.target_id}</code></td>
                <td><code>{e.hash?.slice(0, 12)}</code></td>
              </tr>
            ))}
          </tbody>
        </table>
        )}
        {data?.next_before && <p><button className="secondary" onClick={() => setBefore(data.next_before)}>Older</button></p>}
      </main>
    </>
  );
}
