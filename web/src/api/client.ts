// fetch for /api. Every failure is an ApiError; `locked` also sets the lock.
import { lock as sharedLock, type Lock } from "./lock";
import type { AuthStatus } from "./types";

export class ApiError extends Error {
  constructor(
    /** A code of docs/contracts.md section 7, `offline` (no answer) or `error` (no error body). */
    readonly code: string,
    message: string,
    /** The HTTP status, 0 when there was no answer. */
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export interface RequestOptions {
  method?: string;
  /** Sent as JSON. */
  json?: unknown;
  /** Sent as it is, for audio and images. */
  body?: Blob;
  headers?: Record<string, string>;
}

export interface ClientDeps {
  fetch: typeof fetch;
  lock: Lock;
}

const defaults: ClientDeps = { fetch: (input, init) => fetch(input, init), lock: sharedLock };

function errorBody(value: unknown): { code: string; message: string } | null {
  const error = (value as { error?: { code?: unknown; message?: unknown } } | null)?.error;
  if (typeof error?.code !== "string" || typeof error.message !== "string") return null;
  return { code: error.code, message: error.message };
}

export async function request<T>(path: string, options: RequestOptions = {}, deps: ClientDeps = defaults): Promise<T> {
  const headers = { ...options.headers };
  let body: BodyInit | undefined = options.body;
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.json);
  }

  let response: Response;
  try {
    response = await deps.fetch(path, { method: options.method ?? "GET", headers, body, credentials: "same-origin" });
  } catch {
    throw new ApiError("offline", "Can't reach Jarvis.", 0);
  }

  let data: unknown;
  try {
    data = await response.json();
  } catch {
    data = undefined;
  }

  if (!response.ok) {
    // A 401 may be `no_match` (a wrong PIN or face), which is not a lock.
    const error = errorBody(data) ?? {
      code: response.status === 401 ? "locked" : "error",
      message: `The request failed (${String(response.status)}).`,
    };
    if (error.code === "locked") deps.lock.set(true);
    throw new ApiError(error.code, error.message, response.status);
  }
  if (data === undefined) throw new ApiError("error", "The answer was not understood.", response.status);
  return data as T;
}

export const authStatus = (deps?: ClientDeps): Promise<AuthStatus> => request("/api/auth/status", {}, deps);
