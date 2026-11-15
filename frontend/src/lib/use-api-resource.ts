"use client";

import { useEffect, useState } from "react";
import { apiJson } from "@/lib/api";

interface Settled<T> {
  path: string;
  data?: T;
  error?: string;
}

export interface ApiResource<T> {
  data: T | undefined;
  error: string;
  loading: boolean;
}

/**
 * Fetches an authenticated JSON resource whenever `path` changes.
 * Results are tagged with their path, so stale responses are ignored and
 * loading is derived instead of being set synchronously inside the effect.
 */
export function useApiResource<T>(path: string | null): ApiResource<T> {
  const [settled, setSettled] = useState<Settled<T> | null>(null);

  useEffect(() => {
    if (!path) return;
    let alive = true;
    apiJson<T>(path)
      .then((data) => alive && setSettled({ path, data }))
      .catch((reason: unknown) => alive && setSettled({ path, error: reason instanceof Error ? reason.message : "Unknown error" }));
    return () => {
      alive = false;
    };
  }, [path]);

  const current = settled?.path === path ? settled : null;
  return {
    data: current?.data,
    error: current?.error ?? "",
    loading: Boolean(path) && !current,
  };
}
