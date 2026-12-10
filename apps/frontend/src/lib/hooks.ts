"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "@/lib/api/client";

export interface ResourceState<T> {
  data: T | null;
  error: string | null;
  errorCode: string | null;
  loading: boolean;
  reload: () => Promise<void>;
}

/** Loads an async resource and exposes loading/error state plus a reload. */
export function useResource<T>(
  loader: () => Promise<T>,
  options: { key?: string; enabled?: boolean } = {},
): ResourceState<T> {
  const { key = "default", enabled = true } = options;
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const [loading, setLoading] = useState(enabled);
  const loaderRef = useRef(loader);

  // Sync after commit so the latest loader is used without mutating a ref in render.
  useEffect(() => {
    loaderRef.current = loader;
  }, [loader]);

  const reload = useCallback(async () => {
    if (!enabled) return;
    setLoading(true);
    setError(null);
    setErrorCode(null);
    try {
      setData(await loaderRef.current());
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(caught.message);
        setErrorCode(caught.code);
      } else if (caught instanceof Error) {
        setError(caught.message);
      } else {
        setError("Unexpected error");
      }
    } finally {
      setLoading(false);
    }
  }, [enabled]);

  useEffect(() => {
    void reload();
  }, [reload, key]);

  return { data, error, errorCode, loading, reload };
}

export function errorMessage(caught: unknown): string {
  if (caught instanceof ApiError) return caught.message;
  if (caught instanceof Error) return caught.message;
  return "Unexpected error";
}
