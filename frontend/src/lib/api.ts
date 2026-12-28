import type { Me } from "./types";

const BASE = "/api/v1";

export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status = 0,
    readonly retryAfter: number | null = null,
  ) {
    super(message);
  }
}

let csrfToken: string | null = null;

async function send(path: string, init: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(BASE + path, { ...init, credentials: "same-origin" });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError("network", "The server could not be reached.");
  }
  if (response.ok) return response;
  const body = await response.json().catch(() => null);
  throw new ApiError(
    body?.error?.code ?? "unknown",
    body?.error?.message ?? response.statusText,
    response.status,
    Number(response.headers.get("retry-after")) || null,
  );
}

export async function loadMe(): Promise<Me> {
  const me: Me = await (await send("/me", {})).json();
  csrfToken = me.csrf_token;
  return me;
}

type Options = { method?: string; body?: unknown; signal?: AbortSignal };

/** Sends a request and adds the CSRF token to everything that changes data. */
export async function request(path: string, { method = "GET", body, signal }: Options = {}) {
  const attempt = () => {
    const headers: Record<string, string> = {};
    if (method !== "GET" && csrfToken) headers["X-CSRF-Token"] = csrfToken;
    const isForm = body instanceof FormData;
    if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
    return send(path, {
      method,
      headers,
      signal,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    });
  };
  try {
    return await attempt();
  } catch (error) {
    // The session changed in another tab, so this page still has the old token.
    if (!(error instanceof ApiError) || error.code !== "csrf_failed") throw error;
    await loadMe();
    return attempt();
  }
}

export async function get<T>(path: string): Promise<T> {
  return (await request(path)).json();
}

export async function post<T>(path: string, body?: unknown): Promise<T> {
  return (await request(path, { method: "POST", body })).json();
}
