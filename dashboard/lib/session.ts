// Server side only. The dashboard keeps the API's access and refresh tokens (FR-AUTH-03) in
// HttpOnly, Secure, SameSite=Strict cookies, so page scripts never see them (C.8.2). Requests
// from the pages go through /api/proxy, which adds the token and refreshes it when it expires.
import { cookies, headers as incoming } from "next/headers";

export const API_URL = process.env.API_URL ?? "http://api:8000";
const ACCESS = "wh_access";
const REFRESH = "wh_refresh";
export const TENANT = "wh_tenant";

type Tokens = {
  session_token: string;
  expires_at: string;
  refresh_token: string;
  refresh_expires_at: string;
};

const base = { httpOnly: true, secure: true, sameSite: "strict" as const, path: "/" };

// Parallel 401s (or sequential calls in the same burst before the browser processes Set-Cookie)
// share one refresh call per incoming refresh token so reuse detection is never tripped.
const RECENT_TTL_MS = 2_000;
const MAX_RECENT = 256;
const inflight = new Map<string, Promise<Tokens | null>>();
const recent = new Map<string, { tokens: Tokens; until: number }>();

function pruneRecent(now: number): void {
  for (const [key, entry] of recent) {
    if (now >= entry.until) recent.delete(key);
  }
  while (recent.size > MAX_RECENT) {
    const oldest = recent.keys().next().value;
    if (oldest === undefined) break;
    recent.delete(oldest);
  }
}

export async function saveTokens(tokens: Tokens): Promise<void> {
  const jar = await cookies();
  jar.set(ACCESS, tokens.session_token, { ...base, expires: new Date(tokens.expires_at) });
  jar.set(REFRESH, tokens.refresh_token, { ...base, path: "/api", expires: new Date(tokens.refresh_expires_at) });
}

export async function setTenant(tenantId: string): Promise<void> {
  (await cookies()).set(TENANT, tenantId, { ...base, maxAge: 30 * 24 * 3600 });
}

export async function clearSession(): Promise<void> {
  const jar = await cookies();
  const token = jar.get(REFRESH)?.value;
  if (token) recent.delete(token);
  jar.delete({ name: ACCESS, path: "/" });
  jar.delete({ name: REFRESH, path: "/api" });
  jar.delete({ name: TENANT, path: "/" });
}

async function fetchRotated(token: string, clientIp: string | null): Promise<Tokens | null> {
  const headers: Record<string, string> = { "content-type": "application/json" };
  if (clientIp) headers["x-forwarded-for"] = clientIp;
  const res = await fetch(`${API_URL}/v1/auth/refresh`, {
    method: "POST",
    headers,
    body: JSON.stringify({ refresh_token: token }),
  });
  if (!res.ok) return null;
  const tokens = (await res.json()) as Tokens;
  const now = Date.now();
  pruneRecent(now);
  recent.set(token, { tokens, until: now + RECENT_TTL_MS });
  return tokens;
}

async function refresh(clientIp: string | null): Promise<string | null> {
  const token = (await cookies()).get(REFRESH)?.value;
  if (!token) return null;
  const cached = recent.get(token);
  if (cached && Date.now() < cached.until) {
    await saveTokens(cached.tokens);
    return cached.tokens.session_token;
  }
  recent.delete(token);
  let pending = inflight.get(token);
  if (!pending) {
    pending = fetchRotated(token, clientIp).finally(() => inflight.delete(token));
    inflight.set(token, pending);
  }
  const tokens = await pending;
  if (!tokens) {
    await clearSession(); // a reused or expired token revoked the family: sign in again
    return null;
  }
  await saveTokens(tokens);
  return tokens.session_token;
}

/** Call the API as the signed-in user; one refresh and retry on 401. */
export async function callApi(path: string, init: RequestInit = {}): Promise<Response> {
  const jar = await cookies();
  const client = (await incoming()).get("x-forwarded-for"); // caddy sets it: per-IP limits
  const send = (token: string | undefined) => {
    const headers = new Headers(init.headers);
    if (client) headers.set("x-forwarded-for", client);
    if (token) headers.set("authorization", `Bearer ${token}`);
    const tenant = jar.get(TENANT)?.value;
    if (tenant && !headers.has("x-tenant-id")) headers.set("x-tenant-id", tenant);
    return fetch(`${API_URL}${path}`, { ...init, headers, cache: "no-store" });
  };
  let res = await send(jar.get(ACCESS)?.value);
  if (res.status === 401) {
    const token = await refresh(client);
    if (token) res = await send(token);
  }
  return res;
}
