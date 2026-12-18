"use client";
// Plan limits and daily usage (FR-BIL-02, FR-BIL-03). Owners and admins only; the API says so.
import { useState } from "react";
import Nav from "../nav";
import { api } from "@/lib/api";
import { dailyMessages, monthMessages, usageRange, type Day } from "@/lib/usage";
import { useLoad } from "@/lib/useLoad";

type Report = {
  plan: string;
  limits: { monthly_messages: number | null; applications: number | null; endpoints: number | null };
  totals: { messages_accepted: number; delivery_attempts: number; bytes_delivered: number };
  data: Day[];
};

const limit = (n: number | null) => (n === null ? "no limit" : n.toLocaleString());

export default function Usage() {
  const [{ since, until }] = useState(() => usageRange(new Date()));
  const query = `since=${since}&until=${until}`;
  const { data, error } = useLoad(() => api<Report>(`/usage?${query}`), [query]);
  return (
    <>
      <Nav />
      <main>
        <h1>Usage and plan</h1>
        {error && <p className="error" role="alert">{error}</p>}
        {data && (
          <>
            <div className="card">
              <p>Plan: <strong>{data.plan}</strong></p>
              <p>Messages this month (UTC): {monthMessages(data.data, until).toLocaleString()} (limit: {data.limits.monthly_messages?.toLocaleString() ?? "none"})</p>
              <p>Application limit: {limit(data.limits.applications)} · Endpoint limit: {limit(data.limits.endpoints)}</p>
            </div>

            <h2>Messages accepted per day</h2>
            <BarChart days={dailyMessages(data.data, since, until)} />

            <h2>Daily usage</h2>
            <p><a href={`/api/proxy/usage?${query}&format=csv`} download="usage.csv">Download CSV</a></p>
            <table>
              <thead><tr><th>Date (UTC)</th><th>Messages accepted</th><th>Delivery attempts</th><th>Bytes delivered</th></tr></thead>
              <tbody>
                <tr>
                  <td><strong>{since} to {until}</strong></td>
                  <td><strong>{data.totals.messages_accepted.toLocaleString()}</strong></td>
                  <td><strong>{data.totals.delivery_attempts.toLocaleString()}</strong></td>
                  <td><strong>{data.totals.bytes_delivered.toLocaleString()}</strong></td>
                </tr>
                {[...data.data].reverse().map((d) => (
                  <tr key={d.date}>
                    <td>{d.date}</td><td>{d.messages_accepted.toLocaleString()}</td>
                    <td>{d.delivery_attempts.toLocaleString()}</td><td>{d.bytes_delivered.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </main>
    </>
  );
}

/** One bar per day, the value on hover; the table below has the same numbers. */
function BarChart({ days }: { days: { date: string; value: number }[] }) {
  const top = 20, base = 130, slot = 720 / days.length, width = slot - 2;
  const max = Math.max(...days.map((d) => d.value));
  return (
    <svg className="chart" viewBox="0 0 720 150" role="img"
      aria-label={`Messages accepted per day, at most ${max.toLocaleString()}. The table below has every value.`}>
      <text x={0} y={12}>Highest day: {max.toLocaleString()}</text>
      {days.map((d, i) => {
        const x = i * slot + 1;
        const height = max ? (d.value / max) * (base - top) : 0;
        const r = Math.min(4, height);
        return (
          <g key={d.date}>
            <title>{`${d.date}: ${d.value.toLocaleString()}`}</title>
            <rect className="hit" x={i * slot} y={top} width={slot} height={base - top} />
            {height > 0 && (
              <path d={`M${x},${base} v${r - height} q0,${-r} ${r},${-r} h${width - 2 * r} q${r},0 ${r},${r} v${height - r} z`} />
            )}
          </g>
        );
      })}
      <line x1={0} x2={720} y1={base} y2={base} />
      <text x={0} y={146}>{days[0].date}</text>
      <text x={720} y={146} textAnchor="end">{days[days.length - 1].date}</text>
    </svg>
  );
}
