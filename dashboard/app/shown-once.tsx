"use client";
// A secret the API returns only once, with a copy button. `clear` must drop it from the
// parent's state: called by "Done" and when the page is left, because the browser may keep a
// left page in memory for its Back button.
import { useEffect, useState } from "react";

export default function ShownOnce({ label, value, clear }: { label: string; value: string; clear: () => void }) {
  const [copied, setCopied] = useState("");
  useEffect(() => {
    window.addEventListener("pagehide", clear);
    return () => window.removeEventListener("pagehide", clear);
  }, [clear]);
  const copy = () => navigator.clipboard.writeText(value).then(
    () => setCopied("Copied."),
    () => setCopied("Copying failed: select the text and copy it."),
  );
  return (
    <div className="card">
      <p><strong>{label}</strong> Copy it now: you won&apos;t see this again.</p>
      <p className="secret mono">{value}</p>
      <button type="button" onClick={copy}>Copy</button>{" "}
      <button type="button" className="secondary" onClick={clear}>Done</button>{" "}
      <span className="muted" role="status">{copied}</span>
    </div>
  );
}
