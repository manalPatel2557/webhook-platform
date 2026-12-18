// Replay of one message (FR-LOG-03) and the bulk replay task (FR-LOG-04).
export const POLL_MS = 2000;

/** Only an open task is asked for again; done, failed or an unknown status ends the polling. */
export function isOpen(status: string | undefined): boolean {
  return status === "pending" || status === "running";
}

/** What a single replay did; the API answers 202 with no jobs when no endpoint is enabled. */
export function replayResult(jobs: number): string {
  if (jobs === 0) return "Nothing was replayed: no endpoint that received this message is still enabled.";
  return `Replay queued for ${jobs} ${jobs === 1 ? "endpoint" : "endpoints"}.`;
}
