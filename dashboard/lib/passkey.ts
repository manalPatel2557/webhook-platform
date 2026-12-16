// Passkeys (FR-AUTH-02) with the browser's own JSON helpers for WebAuthn options.
// shortcut: needs a browser with PublicKeyCredential.parse*OptionsFromJSON (Chrome 129+,
// Firefox 119+, Safari 18.4+); add a base64url converter if older browsers must work.
"use client";
import { api, session } from "./api";

type Options = { challenge_id: string; options: Record<string, unknown> };
type JsonCredential = Credential & { toJSON(): Record<string, unknown> };
type WithJson = typeof PublicKeyCredential & {
  parseCreationOptionsFromJSON(o: unknown): PublicKeyCredentialCreationOptions;
  parseRequestOptionsFromJSON(o: unknown): PublicKeyCredentialRequestOptions;
};
const Pkc = () => PublicKeyCredential as WithJson;

export const passkeysSupported = () =>
  typeof window !== "undefined" && "parseRequestOptionsFromJSON" in (window.PublicKeyCredential ?? {});

/** Signed in: create a passkey on this device and register it. */
export async function addPasskey(): Promise<void> {
  const { challenge_id, options } = await api<Options>("/auth/passkeys/register/options", "POST", {});
  const created = (await navigator.credentials.create({ publicKey: Pkc().parseCreationOptionsFromJSON(options) })) as JsonCredential;
  await api("/auth/passkeys/register", "POST", { challenge_id, credential: created.toJSON() });
}

/** Signed out: the browser offers this site's passkeys; the session cookies are set on success. */
export async function signInWithPasskey(): Promise<Response> {
  const started = await session("POST", { mode: "passkey-options" });
  if (!started.ok) return started;
  const { challenge_id, options } = (await started.json()) as Options;
  const got = (await navigator.credentials.get({ publicKey: Pkc().parseRequestOptionsFromJSON(options) })) as JsonCredential;
  return session("POST", { mode: "passkey", challenge_id, credential: got.toJSON() });
}
