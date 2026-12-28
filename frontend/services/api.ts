import type { Session } from "@/types/api";

/** The access token lives in memory only. The refresh token is an httpOnly cookie this code cannot read. */
let accessToken: string | null = null;
let organisationId: string | null = null;
let onSignedOut: () => void = () => {};
let refreshing: Promise<boolean> | null = null;

export type FieldErrors = Record<string, string>;

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: unknown = null,
  ) {
    super(message);
  }

  get fields(): FieldErrors {
    if (this.code !== "validation_error" || !Array.isArray(this.details)) return {};
    return Object.fromEntries(this.details.map((d: { field: string; message: string }) => [d.field, d.message]));
  }
}

export const setAccessToken = (token: string | null) => void (accessToken = token);
export const setOrganisation = (id: string | null) => void (organisationId = id);
export const setSignedOutHandler = (handler: () => void) => void (onSignedOut = handler);

type Options = { method?: string; json?: unknown; form?: FormData; auth?: boolean; headers?: Record<string, string> };

async function send(path: string, { method, json, form, headers: extra }: Options): Promise<Response> {
  const headers: Record<string, string> = { ...extra };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (organisationId) headers["X-Organisation-Id"] = organisationId;
  if (json !== undefined) headers["Content-Type"] = "application/json";
  try {
    return await fetch(`/api/v1${path}`, {
      method: method ?? (json !== undefined || form ? "POST" : "GET"),
      headers,
      body: form ?? (json !== undefined ? JSON.stringify(json) : undefined),
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(0, "network", "The server could not be reached. Check your connection and try again.");
  }
}

async function toError(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => null);
  const error = body?.error;
  return error
    ? new ApiError(response.status, error.code, error.message, error.details)
    : new ApiError(response.status, "unexpected", "The service is unavailable right now. Try again shortly.");
}

/** Get a new access token. Concurrent callers share one request. Resolves false when signed out. */
export function refreshSession(): Promise<boolean> {
  refreshing ??= (async () => {
    try {
      const response = await send("/auth/refresh", { method: "POST" });
      if (response.ok) {
        accessToken = ((await response.json()) as Session).access_token;
        return true;
      }
      if (response.status === 401) {
        accessToken = null;
        return false;
      }
      throw await toError(response); // an outage is not a sign-out
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

export async function api<T = void>(path: string, options: Options = {}): Promise<T> {
  let response = await send(path, options);
  if (response.status === 401 && options.auth !== false) {
    if (await refreshSession()) response = await send(path, options);
    if (response.status === 401) onSignedOut();
  }
  if (!response.ok) throw await toError(response);
  return (response.status === 204 ? undefined : await response.json()) as T;
}
