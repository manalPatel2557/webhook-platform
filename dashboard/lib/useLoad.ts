"use client";
import { useCallback, useEffect, useState } from "react";
import type { ApiError } from "@/lib/api";

/** Load data once and on reload(); keeps the last error to show. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(() => {
    setError("");
    load().then(
      (value) => {
        setData(value);
        setError("");
      },
      (e: ApiError) => setError(e.message),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(reload, [reload]);
  return { data, error, setError, reload };
}

/** Run an action, show its error, reload on success. */
export function act(setError: (m: string) => void, reload: () => void) {
  return async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
      reload();
    } catch (e) {
      setError((e as ApiError).message);
    }
  };
}
