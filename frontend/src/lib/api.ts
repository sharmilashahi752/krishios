// Small fetch wrapper for the Django REST API (JWT in localStorage).
import { td, tr } from "./i18n";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

const ACCESS = "krishios.access";
const REFRESH = "krishios.refresh";

export function saveTokens(access: string, refresh: string) {
  localStorage.setItem(ACCESS, access);
  localStorage.setItem(REFRESH, refresh);
}

export function clearTokens() {
  localStorage.removeItem(ACCESS);
  localStorage.removeItem(REFRESH);
}

export function hasToken() {
  return typeof window !== "undefined" && !!localStorage.getItem(ACCESS);
}

export class ApiError extends Error {
  constructor(public status: number, public data: unknown) {
    super(formatError(data) || tr("Request failed ({status})", { status }));
  }
}

function formatError(data: unknown): string {
  if (!data) return "";
  if (typeof data === "string") return td(data);
  if (Array.isArray(data)) return data.map(formatError).join(" ");
  if (typeof data === "object") {
    return Object.entries(data as Record<string, unknown>)
      .map(([k, v]) => (k === "detail" || k === "non_field_errors" ? formatError(v) : `${td(k.replaceAll("_", " "))}: ${formatError(v)}`))
      .join(" ");
  }
  return String(data);
}

/** fetch, but a server that cannot be reached gives a message people understand. */
async function send(url: string, init: RequestInit) {
  try {
    return await fetch(url, init);
  } catch {
    throw new ApiError(0, tr("KrishiOS could not reach the server. Check your connection and try again."));
  }
}

/** Run a one-click action (delete, mark paid…) and tell the user if it was refused. */
export async function orAlert(action: () => Promise<unknown>) {
  try {
    await action();
  } catch (e) {
    alert((e as Error).message);
  }
}

async function refreshAccess(): Promise<boolean> {
  const refresh = localStorage.getItem(REFRESH);
  if (!refresh) return false;
  const r = await send(`${API_URL}/auth/token/refresh/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh }),
  });
  if (!r.ok) return false;
  const d = await r.json();
  localStorage.setItem(ACCESS, d.access);
  return true;
}

export async function api<T = unknown>(path: string, options: { method?: string; body?: unknown } = {}, retry = true): Promise<T> {
  const token = typeof window !== "undefined" ? localStorage.getItem(ACCESS) : null;
  const r = await send(`${API_URL}${path}`, {
    method: options.method ?? "GET",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  });
  if (r.status === 401 && retry && (await refreshAccess())) {
    return api<T>(path, options, false);
  }
  if (r.status === 401) {
    clearTokens();
    if (typeof window !== "undefined" && !location.pathname.startsWith("/login")) location.href = "/login";
  }
  if (r.status === 204) return undefined as T;
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, data);
  return data as T;
}

export const post = <T,>(path: string, body: unknown) => api<T>(path, { method: "POST", body });
export const patch = <T,>(path: string, body: unknown) => api<T>(path, { method: "PATCH", body });
export const del = (path: string, body?: unknown) => api(path, { method: "DELETE", body });

/** multipart/form-data POST (photos, documents). */
export async function upload<T = unknown>(path: string, form: FormData, retry = true): Promise<T> {
  const token = localStorage.getItem(ACCESS);
  const r = await send(`${API_URL}${path}`, { method: "POST", headers: token ? { Authorization: `Bearer ${token}` } : {}, body: form });
  if (r.status === 401 && retry && (await refreshAccess())) return upload<T>(path, form, false);
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, data);
  return data as T;
}

/** Fetch a protected file (e.g. a leaf photo) and return an object URL for <img src>. */
export async function blobUrl(path: string, retry = true): Promise<string> {
  const token = localStorage.getItem(ACCESS);
  const r = await send(`${API_URL}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (r.status === 401 && retry && (await refreshAccess())) return blobUrl(path, false);
  if (!r.ok) throw new ApiError(r.status, null);
  return URL.createObjectURL(await r.blob());
}
