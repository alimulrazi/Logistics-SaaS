import type { Session } from "./types";

const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail: unknown) { super(message); }
}

type Init = { method?: string; body?: unknown };

// The access token lives only in this variable. The refresh token is an HttpOnly cookie.
let accessToken: string | null = null;
let refreshing: Promise<Session | null> | null = null;
let onSignedOut = () => {};
export const setSignedOutHandler = (handler: () => void) => { onSignedOut = handler; };

async function send<T>(path: string, init: Init = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  let body: BodyInit | undefined;
  if (init.body instanceof FormData) body = init.body;
  else if (init.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(init.body);
  }
  const response = await fetch(BASE + path, { method: init.method ?? "GET", headers, body, credentials: "include" });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const d = data?.detail;
    const message = typeof d === "string" ? d : d?.message ?? (Array.isArray(d) ? d.map((e) => `${e.loc.at(-1)}: ${e.msg}`).join("; ") : response.statusText);
    throw new ApiError(response.status, message, d);
  }
  return data as T;
}

/** One refresh at a time, also across tabs: reusing a rotated token signs the user out. */
export function refreshSession(): Promise<Session | null> {
  const run = async () => {
    try {
      const session = await send<Session>("/auth/refresh", { method: "POST" });
      accessToken = session.access_token;
      return session;
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) { accessToken = null; return null; }
      throw err;
    }
  };
  refreshing ??= Promise.resolve(navigator.locks ? navigator.locks.request("auth-refresh", run) : run())
    .finally(() => { refreshing = null; });
  return refreshing;
}

export async function api<T>(path: string, init: Init = {}): Promise<T> {
  try {
    return await send<T>(path, init);
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 401) throw err;
    if (!(await refreshSession())) { onSignedOut(); throw err; }
    return send<T>(path, init); // retry once with the new token
  }
}

export async function login(body: unknown): Promise<Session> {
  const session = await send<Session>("/auth/login", { method: "POST", body });
  accessToken = session.access_token;
  return session;
}

export async function logout(): Promise<void> {
  await send("/auth/logout", { method: "POST" });
  accessToken = null;
}
