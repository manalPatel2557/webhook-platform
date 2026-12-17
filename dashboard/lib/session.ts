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

// Parallel 401s share one in-flight refresh call per incoming refresh token so concurrent
// requests in the same render do not trip reuse detection; after it finishes, reuse still trips.
const inflight = new Map<string, Promise<Tokens | null>>();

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
  return (await res.json()) as Tokens;
}

async function refresh(clientIp: string | null): Promise<string | null> {
  const token = (await cookies()).get(REFRESH)?.value;
  if (!token) return null;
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
