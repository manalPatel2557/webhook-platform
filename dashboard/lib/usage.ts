// Dates and sums for the usage page (FR-BIL-01 to FR-BIL-03). Usage days are UTC days.
export type Day = { date: string; messages_accepted: number; delivery_attempts: number; bytes_delivered: number };

const DAY_MS = 86_400_000;

function iso(ms: number): string {
  return new Date(ms).toISOString().slice(0, 10);
}

/** The last 30 days, and always the whole current month, which the message limit is for. */
export function usageRange(now: Date): { since: string; until: string } {
  const month = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 1);
  return { since: iso(Math.min(month, now.getTime() - 29 * DAY_MS)), until: iso(now.getTime()) };
}

/** Messages accepted in the month of `until`. */
export function monthMessages(days: Day[], until: string): number {
  return days.filter((d) => d.date.startsWith(until.slice(0, 7))).reduce((sum, d) => sum + d.messages_accepted, 0);
}

/** One value per day of the range: the API leaves out days without usage. */
export function dailyMessages(days: Day[], since: string, until: string): { date: string; value: number }[] {
  const byDate = new Map(days.map((d) => [d.date, d.messages_accepted]));
  const filled = [];
  for (let at = Date.parse(since); at <= Date.parse(until); at += DAY_MS) {
    filled.push({ date: iso(at), value: byDate.get(iso(at)) ?? 0 });
  }
  return filled;
}
