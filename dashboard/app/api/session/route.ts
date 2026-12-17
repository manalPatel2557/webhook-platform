// Sign in, register, pick a tenant, sign out. Tokens go into HttpOnly cookies only.
import { NextRequest } from "next/server";
import { API_URL, callApi, clearSession, saveTokens, setTenant } from "@/lib/session";

const ROUTES = {
  login: "login",
  register: "register",
  "passkey-options": "passkeys/login/options", // FR-AUTH-02
  passkey: "passkeys/login",
};

function sameOrigin(req: NextRequest): boolean {
  return req.headers.get("x-dashboard") === "1";
}

export async function POST(req: NextRequest): Promise<Response> {
  if (!sameOrigin(req)) return Response.json({ error: { message: "Missing x-dashboard header." } }, { status: 403 });
  const { mode, ...body } = (await req.json()) as { mode: string } & Record<string, unknown>;
  const target = Object.hasOwn(ROUTES, mode) ? ROUTES[mode as keyof typeof ROUTES] : undefined;
  if (!target) {
    return Response.json({ error: { code: "bad_request", message: "Unknown session mode." } }, { status: 400 });
  }
  const headers: Record<string, string> = { "content-type": "application/json" };
  const clientIp = req.headers.get("x-forwarded-for");
  if (clientIp) headers["x-forwarded-for"] = clientIp;
  const res = await fetch(`${API_URL}/v1/auth/${target}`, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) return Response.json(data, { status: res.status });
  if (mode === "passkey-options") return Response.json(data); // a challenge, no tokens yet
  await saveTokens(data);
  const first = data.tenant?.id ?? data.memberships?.[0]?.tenant_id;
  if (first) await setTenant(first);
  return Response.json({ ok: true });
}

export async function GET(): Promise<Response> {
  const res = await callApi("/v1/auth/me");
  return new Response(await res.text(), { status: res.status, headers: { "content-type": "application/json" } });
}

export async function PUT(req: NextRequest): Promise<Response> {
  if (!sameOrigin(req)) return Response.json({ error: { message: "Missing x-dashboard header." } }, { status: 403 });
  const { tenant_id } = (await req.json()) as { tenant_id: string };
  await setTenant(tenant_id);
  return Response.json({ ok: true });
}

export async function DELETE(req: NextRequest): Promise<Response> {
  if (!sameOrigin(req)) return Response.json({ error: { message: "Missing x-dashboard header." } }, { status: 403 });
  await callApi("/v1/auth/logout", { method: "POST" });
  await clearSession();
  return new Response(null, { status: 204 });
}
