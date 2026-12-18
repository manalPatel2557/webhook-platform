// Form fields -> API request bodies. Pure functions, tested in forms.test.mjs; the field names
// are those of backend/openapi.json.
export type Json = Record<string, unknown>;

function text(form: FormData, name: string): string {
  return String(form.get(name) ?? "").trim();
}

/** A stored JSON object as the text of its textarea. */
export function showJson(value: Json | null): string {
  return value ? JSON.stringify(value, null, 2) : "";
}

/** The JSON object in `source`, or null when it is empty. Throws an error to show. */
export function parseJsonObject(source: string, label: string): Json | null {
  if (!source.trim()) return null;
  let value: unknown;
  try {
    value = JSON.parse(source);
  } catch (e) {
    throw new Error(`${label} is not valid JSON: ${(e as Error).message}`);
  }
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error(`${label} must be a JSON object.`);
  }
  return value as Json;
}

/** `{[name]: value}` when the textarea was edited, `{}` when not: an untouched value is not
 * sent back, because JavaScript may round its large numbers. Empty means null (remove it). */
function jsonChange(form: FormData, name: string, label: string, current: Json | null): Json {
  const source = String(form.get(name) ?? "").replace(/\r\n/g, "\n");
  return source === showJson(current) ? {} : { [name]: parseJsonObject(source, label) };
}

export function newEventType(form: FormData): Json {
  return {
    name: text(form, "name"),
    description: text(form, "description") || null,
    schema: parseJsonObject(text(form, "schema"), "Schema"),
  };
}

export function eventTypePatch(form: FormData, current: { schema: Json | null }): Json {
  return {
    description: text(form, "description") || null,
    ...jsonChange(form, "schema", "Schema", current.schema),
  };
}

function commaList(value: string): string[] {
  return value.split(",").map((part) => part.trim()).filter(Boolean);
}

function filters(form: FormData): string[] {
  const found = commaList(text(form, "filters"));
  return found.length ? found : ["*"];
}

/** The create body of the chosen kind: http, s3 (FR-DST-02) or kafka (FR-DST-01). Credentials
 * go out as typed, without trimming. */
export function newEndpoint(form: FormData): Json {
  const kind = text(form, "kind") || "http";
  const common = {
    kind,
    filters: filters(form),
    ordered: form.has("ordered"),
    transform: parseJsonObject(text(form, "transform"), "Transform"),
  };
  if (kind === "kafka") {
    return { // no url: the API names the endpoint after its first broker and topic
      ...common,
      kafka: {
        brokers: commaList(text(form, "brokers")),
        topic: text(form, "topic"),
        sasl_username: text(form, "sasl_username") || null,
        sasl_password: String(form.get("sasl_password") ?? "") || null,
        tls: form.has("tls"),
      },
    };
  }
  const url = text(form, "url");
  if (kind !== "s3") return { ...common, url };
  return {
    ...common,
    url,
    s3: {
      bucket: text(form, "bucket"),
      region: text(form, "region") || "us-east-1",
      prefix: text(form, "prefix"),
      access_key_id: text(form, "access_key_id"),
      secret_access_key: String(form.get("secret_access_key") ?? ""),
    },
  };
}

/** The API has no field to change a kind or its destination settings. The URL is sent only
 * when it changed, because the API resolves and checks it again. */
export function endpointPatch(form: FormData, current: { url: string; transform: Json | null }): Json {
  const url = text(form, "url");
  return {
    ...(url && url !== current.url ? { url } : {}),
    filters: filters(form),
    ordered: form.has("ordered"),
    ...jsonChange(form, "transform", "Transform", current.transform),
  };
}

type Source = { event_type: string };

/** Create body, or the patch of `current` (FR-INB-01, FR-INB-02). An empty secret is left out:
 * the API makes one on create and keeps the old one on a patch. An unchanged event type is left
 * out of a patch, so a source whose type was archived can still be edited. */
export function inboundSource(form: FormData, current?: Source): Json {
  const scheme = text(form, "scheme");
  const eventType = text(form, "event_type");
  const secret = String(form.get("secret") ?? "");
  return {
    name: text(form, "name"),
    ...(eventType === current?.event_type ? {} : { event_type: eventType }),
    scheme,
    ...(scheme === "hmac_sha256" ? { header_name: text(form, "header_name"), encoding: text(form, "encoding") } : {}),
    ...(secret ? { secret } : {}),
  };
}
