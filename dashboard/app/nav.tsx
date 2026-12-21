"use client";
import { useEffect, useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { session } from "@/lib/api";
import { addPasskey, passkeysSupported } from "@/lib/passkey";
import { isManager } from "@/lib/role";
import { useMe } from "@/lib/useMe";
import { Icon, type IconName } from "./icons";

/** One sidebar link; highlighted when it is the current page (or a page below it). */
function Item({ href, icon, label, path }: { href: string; icon: IconName; label: string; path: string }) {
  const active = href === "/" ? path === "/" || path.startsWith("/apps") : path.startsWith(href);
  return (
    <a href={href} className={active ? "navlink active" : "navlink"}>
      <Icon name={icon} />
      {label}
    </a>
  );
}

/** A collapsible sidebar section, open by default. */
function Group({ icon, title, children }: { icon: IconName; title: string; children: ReactNode }) {
  return (
    <details open>
      <summary><Icon name={icon} />{title}<span className="chev"><Icon name="chevron" /></span></summary>
      {children}
    </details>
  );
}

export default function Nav() {
  const me = useMe();
  const path = usePathname() ?? "/";
  const [canPasskey, setCanPasskey] = useState(false); // known only in the browser
  useEffect(() => setCanPasskey(passkeysSupported()), []);
  const pick = async (tenant_id: string) => {
    await session("PUT", { tenant_id });
    window.location.href = "/";
  };
  const email = me?.user.email ?? "";
  const only = me?.memberships.length === 1 ? me.memberships[0] : null;
  return (
    <>
      <nav className="sidebar">
        <a href="/" className="brand"><span className="logo">W</span>Webhooks Dashboard</a>
        <div className="links">
          <Group icon="dispatch" title="Delivery">
            <Item href="/" icon="apps" label="Applications" path={path} />
            <Item href="/event-types" icon="types" label="Event types" path={path} />
            {isManager(me?.role) && <Item href="/usage" icon="usage" label="Usage" path={path} />}
          </Group>
          <Group icon="access" title="Access">
            <Item href="/keys" icon="keys" label="API keys" path={path} />
            <Item href="/members" icon="members" label="Members" path={path} />
            <Item href="/audit" icon="audit" label="Audit log" path={path} />
          </Group>
          <div className="navgroup">
            {me?.role === "owner" && <Item href="/settings" icon="settings" label="Settings" path={path} />}
          </div>
        </div>
        <div className="user">
          <div className="who">
            <span className="avatar">{email.slice(0, 2).toUpperCase()}</span>
            <span className="email">{email}</span>
          </div>
          <div className="actions">
            {canPasskey && (
              <button className="secondary" onClick={() =>
                addPasskey().then(() => alert("Passkey added."), () => alert("The passkey was not added."))}>
                Add passkey
              </button>
            )}
            <button className="secondary" onClick={async () => { await session("DELETE"); window.location.href = "/login"; }}>
              Sign out
            </button>
          </div>
        </div>
      </nav>

      <header className="topbar">
        <div className="tenant">
          <span className="flag"><Icon name="globe" /></span>
          <div>
            {me && me.memberships.length > 1 ? (
              <select aria-label="Tenant" onChange={(e) => pick(e.target.value)} defaultValue="">
                <option value="" disabled>Switch tenant</option>
                {me.memberships.map((m) => (
                  <option key={m.tenant_id} value={m.tenant_id}>{m.tenant_name} ({m.role})</option>
                ))}
              </select>
            ) : (
              <div className="name">{only?.tenant_name ?? "Tenant"}</div>
            )}
            <div className="sub">{me?.role ?? "…"}</div>
          </div>
        </div>
        <span className="spacer" />
        <span className="iconbtn" title={email}><Icon name="user" /></span>
        {me && <span className="rolepill">Signed in as {me.role}</span>}
      </header>
    </>
  );
}
