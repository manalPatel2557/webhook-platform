// Pure helpers for /api/proxy/[...path] so path traversal checks and header forwarding
// can be unit-tested without Next.js route bindings.

function isUnsafeSegment(segment: string): boolean {
  if (!segment || segment === "." || segment === "..") return true;
  if (segment.includes("/") || segment.includes("\\")) return true;
  for (let i = 0; i < segment.length; i++) {
    const code = segment.charCodeAt(i);
    if (code < 0x20 || code === 0x7f) return true;
  }
  return false;
}

/** Build `/v1/...` from route segments, or `null` if any segment tries to traverse or break out. */
export function buildProxyPath(segments: string[]): string | null {
  if (segments.length === 0) return null;
  const encoded: string[] = [];
  for (const seg of segments) {
    if (isUnsafeSegment(seg)) return null;
    let cur = seg;
    for (let i = 0; i < 3; i++) {
      let decoded: string;
      try {
        decoded = decodeURIComponent(cur);
      } catch {
        return null;
      }
      if (isUnsafeSegment(decoded)) return null;
      if (decoded === cur) break;
      cur = decoded;
    }
    encoded.push(encodeURIComponent(seg));
  }
  return `/v1/${encoded.join("/")}`;
}

export function proxyResponseHeaders(upstream: Headers): Headers {
  const headers = new Headers({
    "content-type": upstream.get("content-type") ?? "application/json",
    "cache-control": "no-store",
  });
  const retryAfter = upstream.get("retry-after");
  if (retryAfter) headers.set("retry-after", retryAfter);
  const replayed = upstream.get("idempotent-replayed");
  if (replayed) headers.set("idempotent-replayed", replayed);
  return headers;
}
