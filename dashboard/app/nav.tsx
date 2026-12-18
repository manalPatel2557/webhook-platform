"use client";
import { useEffect, useState } from "react";
import { session } from "@/lib/api";
import { addPasskey, passkeysSupported } from "@/lib/passkey";
import { isManager } from "@/lib/role";
import { useMe } from "@/lib/useMe";

export default function Nav() {
  const me = useMe();
  const [canPasskey, setCanPasskey] = useState(false); // known only in the browser
  useEffect(() => setCanPasskey(passkeysSupported()), []);
  const pick = async (tenant_id: string) => {
    await session("PUT", { tenant_id });
    window.location.href = "/";
  };
  return (
    <nav>
      <strong>Webhooks</strong>
      <a href="/">Applications</a>
      <a href="/event-types">Event types</a>
      <a href="/keys">API keys</a>
      <a href="/members">Members</a>
      <a href="/audit">Audit log</a>
      {isManager(me?.role) && <a href="/usage">Usage</a>}
      {me?.role === "owner" && <a href="/settings">Settings</a>}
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
