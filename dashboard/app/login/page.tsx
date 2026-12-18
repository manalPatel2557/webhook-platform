"use client";
import { FormEvent, useEffect, useState } from "react";
import { session } from "@/lib/api";
import { passkeysSupported, signInWithPasskey } from "@/lib/passkey";

export default function Login() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState("");
  const [canPasskey, setCanPasskey] = useState(false); // known only in the browser
  useEffect(() => setCanPasskey(passkeysSupported()), []);
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    const res = await session("POST", { mode, ...form });
    if (res.ok) window.location.href = "/";
    else setError((await res.json())?.error?.message ?? "Sign-in failed.");
  };
  const withPasskey = async () => {
    setError("");
    try {
      const res = await signInWithPasskey();
      if (res.ok) window.location.href = "/";
      else setError((await res.json())?.error?.message ?? "Passkey sign-in failed.");
    } catch {
      setError("Passkey sign-in was cancelled or is not available here.");
    }
  };
  return (
    <form className="login card" method="post" onSubmit={submit}>
      <h1>{mode === "login" ? "Sign in" : "Create an account"}</h1>
      <label>Email<input name="email" type="email" required autoComplete="email" /></label>
      <label>Password<input name="password" type="password" required minLength={mode === "register" ? 12 : 1}
        autoComplete={mode === "login" ? "current-password" : "new-password"} /></label>
      {mode === "register" && <label>Organisation<input name="tenant_name" required maxLength={100} /></label>}
      {error && <p className="error" role="alert">{error}</p>}
      <button type="submit">{mode === "login" ? "Sign in" : "Register"}</button>
      {mode === "login" && canPasskey && (
        <button type="button" className="secondary" onClick={withPasskey}>Sign in with a passkey</button>
      )}
      <button type="button" className="secondary" onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? "New here? Register" : "Have an account? Sign in"}
      </button>
    </form>
  );
}
