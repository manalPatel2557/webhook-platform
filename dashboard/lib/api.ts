// Browser side: every call goes through the dashboard's own /api/proxy (tokens stay in
// HttpOnly cookies). The portal page calls the API directly with its cookie and CSRF token.
"use client";

export type ApiError = { status: number; message: string };

async function parse<T>(res: Response): Promise<T> {
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw { status: res.status, message: data?.error?.message ?? res.statusText } as ApiError;
  }
  return data as T;
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(`/api/proxy${path}`, {
    method,
    headers: method === "GET" ? {} : { "x-dashboard": "1", "content-type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 401 && typeof window !== "undefined") window.location.href = "/login";
  return parse<T>(res);
}

export async function session(method: string, body?: unknown): Promise<Response> {
  return fetch("/api/session", {
    method,
    headers: { "x-dashboard": "1", "content-type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

function cookie(name: string): string | undefined {
  return document.cookie.split("; ").find((c) => c.startsWith(`${name}=`))?.split("=")[1];
}

/** Portal: the session cookie goes along by itself; writes echo the CSRF cookie (FR-POR-03). */
export async function portal<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (method !== "GET") {
    headers["x-csrf-token"] = decodeURIComponent(cookie("wh_portal_csrf") ?? "");
    headers["content-type"] = "application/json";
  }
  const res = await fetch(`/v1${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return parse<T>(res);
}
