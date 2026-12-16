"use client";
import { useEffect, useState } from "react";
import { session } from "@/lib/api";
import { addPasskey, passkeysSupported } from "@/lib/passkey";

type Me = { user: { email: string }; memberships: { tenant_id: string; tenant_name: string; role: string }[] };

export default function Nav() {
  const [me, setMe] = useState<Me | null>(null);
  const [canPasskey, setCanPasskey] = useState(false); // known only in the browser
  useEffect(() => {
    setCanPasskey(passkeysSupported());
    session("GET").then(async (r) => (r.ok ? setMe(await r.json()) : (window.location.href = "/login")));
  }, []);
  const pick = async (tenant_id: string) => {
    await session("PUT", { tenant_id });
    window.location.href = "/";
  };
  return (
    <nav>
      <strong>Webhooks</strong>
      <a href="/">Applications</a>
      <a href="/keys">API keys</a>
      <a href="/members">Members</a>
      <a href="/audit">Audit log</a>
      <span className="spacer" />
      {me && me.memberships.length > 1 && (
        <select aria-label="Tenant" onChange={(e) => pick(e.target.value)} defaultValue="">
          <option value="" disabled>Switch tenant</option>
          {me.memberships.map((m) => (
            <option key={m.tenant_id} value={m.tenant_id}>{m.tenant_name} ({m.role})</option>
          ))}
        </select>
      )}
      <span className="muted">{me?.user.email}</span>
      {canPasskey && (
        <button className="secondary" onClick={() =>
          addPasskey().then(() => alert("Passkey added."), () => alert("The passkey was not added."))}>
          Add passkey
        </button>
      )}
      <button className="secondary" onClick={async () => { await session("DELETE"); window.location.href = "/login"; }}>
        Sign out
      </button>
    </nav>
  );
}
