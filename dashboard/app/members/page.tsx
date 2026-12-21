"use client";
import { FormEvent, useState } from "react";
import Nav from "../nav";
import Empty from "../empty";
import { api, session } from "@/lib/api";
import { act, useLoad } from "@/lib/useLoad";

const ROLES = ["owner", "admin", "developer", "viewer"];
type Member = { user_id: string; email: string; role: string };
type Invitation = { id: string; email: string; role: string; expires_at: string };

export default function Members() {
  const members = useLoad(() => api<{ data: Member[] }>("/members"));
  const invitations = useLoad(() => api<{ data: Invitation[] }>("/members/invitations").catch(() => ({ data: [] })));
  const [token, setToken] = useState("");
  const run = act(members.setError, () => { members.reload(); invitations.reload(); });
  const invite = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget));
    run(async () => setToken((await api<{ token: string }>("/members/invitations", "POST", f)).token));
  };
  const accept = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget));
    run(async () => {
      const joined = await api<{ tenant_id: string }>("/members/invitations/accept", "POST", f);
      await session("PUT", { tenant_id: joined.tenant_id });
      window.location.reload(); // another tenant, another role: the nav must ask again
    });
  };
  return (
    <>
      <Nav />
      <main>
        <div className="pagehead"><h1>Members</h1></div>
        {members.error && <p className="error" role="alert">{members.error}</p>}
        <table>
          <thead><tr><th>Email</th><th>Role</th><th /></tr></thead>
          <tbody>
            {members.data?.data.map((m) => (
              <tr key={m.user_id}>
                <td>{m.email}</td>
                <td>
                  <select aria-label={`Role of ${m.email}`} value={m.role}
                    onChange={(e) => run(() => api(`/members/${m.user_id}`, "PATCH", { role: e.target.value }))}>
                    {ROLES.map((r) => <option key={r}>{r}</option>)}
                  </select>
                </td>
                <td><button className="danger" onClick={() => run(() => api(`/members/${m.user_id}`, "DELETE"))}>Remove</button></td>
              </tr>
            ))}
          </tbody>
        </table>

        <h2>Invite</h2>
        <form className="inline-form" onSubmit={invite}>
          <input name="email" type="email" placeholder="Email" required />
          <select name="role" defaultValue="developer">{ROLES.map((r) => <option key={r}>{r}</option>)}</select>
          <button>Invite</button>
        </form>
        {token && <p className="secret mono">Send this invitation code to the person (valid 7 days, shown once): {token}</p>}
        {invitations.data && invitations.data.data.length === 0 ? (
          <Empty icon="members" title="No Open Invitations" hint="Invite someone by email to give them access to this tenant." />
        ) : (
        <table>
          <thead><tr><th>Open invitation</th><th>Role</th><th>Expires</th><th /></tr></thead>
          <tbody>
            {invitations.data?.data.map((i) => (
              <tr key={i.id}>
                <td>{i.email}</td><td>{i.role}</td><td>{new Date(i.expires_at).toLocaleString()}</td>
                <td><button className="secondary" onClick={() => run(() => api(`/members/invitations/${i.id}`, "DELETE"))}>Revoke</button></td>
              </tr>
            ))}
          </tbody>
        </table>
        )}

        <h2>Join another tenant</h2>
        <form className="inline-form" method="post" onSubmit={accept}>
          <input name="token" placeholder="Invitation code (whi_...)" required size={50} />
          <button>Accept invitation</button>
        </form>
      </main>
    </>
  );
}
