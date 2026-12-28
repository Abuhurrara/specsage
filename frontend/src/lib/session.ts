"use client";

import { useCallback } from "react";
import useSWR, { useSWRConfig } from "swr";
import { ApiError, get, loadMe } from "./api";
import type { Me } from "./types";

/** The signed-in person, null when nobody is signed in, or undefined while loading. */
export function useMe() {
  return useSWR<Me | null>(
    "/me",
    () =>
      loadMe().catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }),
    { revalidateOnFocus: true },
  );
}

/** Reads from the API and keeps the result for other components that need it. */
export function useApi<T>(
  path: string | null,
  options?: { refreshInterval?: (latest: T | undefined) => number; keepPreviousData?: boolean },
) {
  return useSWR<T, unknown>(path, get, {
    // Asking again does not help when the request itself was refused.
    shouldRetryOnError: (error: unknown) => !(error instanceof ApiError) || error.status >= 500,
    ...options,
  });
}

/** Loads everything again whose address starts with the given text. */
export function useRefresh() {
  const { mutate } = useSWRConfig();
  return useCallback(
    (prefix: string) => mutate((key) => typeof key === "string" && key.startsWith(prefix)),
    [mutate],
  );
}

/** The workspace that this browser is looking at. */
export const activeWorkspace = (me: Me) =>
  me.workspaces.find((workspace) => workspace.id === me.active_workspace_id);

/** Where to go after signing in. Only addresses inside the application are followed. */
export function safeNext(next: string | null, lang: string): string {
  return next && /^\/(en|ar)\/app(\/[\w-]*)*(\?c=[\w-]+)?$/.test(next) ? next : `/${lang}/app/chat`;
}

/** Opens a page with a full load, so nothing from the previous person or workspace remains. */
export function openFresh(path: string) {
  window.location.href = path;
}
