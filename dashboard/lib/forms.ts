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
