// The pages' way to the API: /api/proxy/<path> -> API /v1/<path> with the user's token.
// Writes must carry `x-dashboard: 1`: a cross-site form cannot set it, and SameSite=Strict
// cookies are not sent cross-site anyway (CSRF, C.8.2).
import { NextRequest } from "next/server";
import { buildProxyPath, proxyResponseHeaders } from "@/lib/proxy";
import { callApi } from "@/lib/session";

type Ctx = { params: Promise<{ path: string[] }> };

async function forward(req: NextRequest, ctx: Ctx): Promise<Response> {
  if (req.method !== "GET" && req.headers.get("x-dashboard") !== "1") {
    return Response.json({ error: { code: "forbidden", message: "Missing x-dashboard header." } }, { status: 403 });
  }
  const { path } = await ctx.params;
  const upstreamPath = buildProxyPath(path);
  if (!upstreamPath) {
    return Response.json({ error: { code: "bad_request", message: "Invalid proxy path." } }, { status: 400 });
  }
  const query = req.nextUrl.search;
  const body = req.method === "GET" || req.method === "DELETE" ? undefined : await req.text();
  const res = await callApi(`${upstreamPath}${query}`, {
    method: req.method,
    headers: body ? { "content-type": "application/json" } : {},
    body: body || undefined,
    signal: req.signal, // a closed tab ends a live stream upstream too
  });
  // the body is passed through as a stream, so Server-Sent Events arrive as sent (FR-LOG-05)
  return new Response(res.status === 204 ? null : res.body, {
    status: res.status,
    headers: proxyResponseHeaders(res.headers),
  });
}

export { forward as GET, forward as POST, forward as PATCH, forward as DELETE };
