// Small fetch wrapper for the Django REST API.
// The access key lives only in this file's memory. The key that keeps someone signed in is in a
// cookie that scripts cannot read (backend/accounts/session.py).
import { fieldName, td, tr } from "./i18n";
import { forgetCopies, saveCopy, savedCopy } from "./saved";

// The cookie belongs to one host name, so use the one in the address bar.
const LOCAL = typeof window !== "undefined" && location.hostname === "127.0.0.1" ? "127.0.0.1" : "localhost";
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? `http://${LOCAL}:8000/api`;

/** Says that this browser is signed in (not a key). It changes at every sign-in, so other tabs notice. */
const SIGNED_IN = "krishios.signed-in";
/** Someone signed out while the server could not be reached. */
const SIGN_OUT = "krishios.sign-out";

let access: string | null = null;

export function signedIn(key: string) {
  access = key;
  forgetCopies(); // they may be someone else's
  localStorage.removeItem(SIGN_OUT);
  localStorage.setItem(SIGNED_IN, String(Date.now()));
}

export function forgetSignIn() {
  access = null;
  forgetCopies();
  localStorage.removeItem(SIGNED_IN);
}

export function isSignedIn() {
  return typeof window !== "undefined" && !!localStorage.getItem(SIGNED_IN);
}

/** Sign out here and on the server. Without a connection the server hears it at the next visit. */
export async function signOut() {
  forgetSignIn();
  localStorage.setItem(SIGN_OUT, "1");
  await finishSignOut();
}

export async function finishSignOut() {
  if (!localStorage.getItem(SIGN_OUT)) return;
  const r = await fetch(`${API_URL}/auth/logout/`, { method: "POST", credentials: "include" }).catch(() => null);
  if (r?.ok) localStorage.removeItem(SIGN_OUT);
}

/** Runs when another tab signs in or out, so this one does not go on as someone else. */
export function onOtherTab(run: () => void) {
  const listen = (e: StorageEvent) => e.key === SIGNED_IN && run();
  window.addEventListener("storage", listen);
  return () => window.removeEventListener("storage", listen);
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
      .map(([k, v]) => (k === "detail" || k === "non_field_errors" ? formatError(v) : `${fieldName(k)}: ${formatError(v)}`))
      .join(" ");
  }
  return String(data);
}

/** Whether the server answered last time; null means it did, a number is the age of the copy shown. */
let offline: number | null = null;
const watchers = new Set<() => void>();
function setOffline(v: number | null) {
  if (v === offline) return;
  offline = v;
  watchers.forEach((w) => w());
}
export const connection = {
  offlineSince: () => offline,
  listen: (run: () => void) => {
    watchers.add(run);
    return () => void watchers.delete(run);
  },
};

/** fetch, but a server that cannot be reached gives a message people understand. */
async function send(url: string, init: RequestInit) {
  try {
    const r = await fetch(url, init);
    setOffline(null);
    return r;
  } catch {
    setOffline(offline ?? 0);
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

let renewing: Promise<boolean> | null = null;

/** Get a new access key with the cookie. Requests that need one at the same moment share it. */
function renew(): Promise<boolean> {
  renewing ??= (async () => {
    const r = await send(`${API_URL}/auth/token/refresh/`, { method: "POST", credentials: "include" });
    if (r.status >= 500) throw new ApiError(r.status, null); // the server is ill, not the sign-in
    access = r.ok ? (await r.json()).access : null;
    return r.ok;
  })().finally(() => {
    renewing = null;
  });
  return renewing;
}

/** fetch with the access key, which is renewed when it is missing or too old. */
async function authorized(path: string, init: RequestInit = {}) {
  const call = () =>
    send(`${API_URL}${path}`, {
      ...init,
      // The sign-in cookie is only for these addresses.
      credentials: path.startsWith("/auth/") ? "include" : "same-origin",
      headers: { ...init.headers, ...(access ? { Authorization: `Bearer ${access}` } : {}) },
    });
  if (!access && isSignedIn()) await renew();
  const used = access;
  const r = await call();
  if (r.status === 401 && used && (await renew())) return call();
  return r;
}

export async function api<T = unknown>(path: string, options: { method?: string; body?: unknown; key?: string; waitMs?: number } = {}): Promise<T> {
  const reading = !options.method || options.method === "GET";
  let r: Response;
  try {
    r = await authorized(path, {
      method: options.method ?? "GET",
      signal: options.waitMs ? AbortSignal.timeout(options.waitMs) : undefined,
      headers: { "Content-Type": "application/json", ...(options.key ? { "Idempotency-Key": options.key } : {}) },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
  } catch (e) {
    const copy = reading && e instanceof ApiError && e.status === 0 ? savedCopy(path) : null;
    if (!copy) throw e;
    setOffline(copy.at);
    return copy.data as T;
  }
  if (r.status === 401) {
    forgetSignIn();
    if (typeof window !== "undefined" && !location.pathname.startsWith("/login")) location.href = "/login";
  }
  if (r.status === 204) return undefined as T;
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, data);
  if (reading) saveCopy(path, data);
  return data as T;
}

export const post = <T,>(path: string, body: unknown) => api<T>(path, { method: "POST", body });
/** Records whose answer never came, by what was sent: the server may have saved them. */
const unanswered = new Map<string, { key: string; at: number }>();
const SAME_RECORD_MS = 10 * 60_000; // later, the same words are a new record

/** Sends a new record with a number. After a lost answer, the same record gets the same number again, so
 *  the server saves it once. */
export async function once<T>(path: string, body: unknown, send: (key: string) => Promise<T>): Promise<T> {
  const what = path + JSON.stringify(body);
  const old = unanswered.get(what);
  const key = old && Date.now() - old.at < SAME_RECORD_MS ? old.key : crypto.randomUUID();
  try {
    const answer = await send(key);
    unanswered.delete(what);
    return answer;
  } catch (e) {
    if (e instanceof ApiError && (e.status === 0 || e.status >= 500)) unanswered.set(what, { key, at: Date.now() });
    else unanswered.delete(what);
    throw e;
  }
}
/** The record is kept somewhere else now, so the next one with the same words is a new one. */
export const forgetUnanswered = (path: string, body: unknown) => void unanswered.delete(path + JSON.stringify(body));

/** post for a new record. The answer can be just "Already saved.", so do not read it. */
export async function postOnce(path: string, body: unknown): Promise<void> {
  await once(path, body, (key) => api(path, { method: "POST", body, key }));
}
export const patch = <T,>(path: string, body: unknown) => api<T>(path, { method: "PATCH", body });
export const del = (path: string, body?: unknown) => api(path, { method: "DELETE", body });

/** multipart/form-data POST (photos, documents). */
export async function upload<T = unknown>(path: string, form: FormData, key?: string): Promise<T> {
  const r = await authorized(path, { method: "POST", body: form, headers: key ? { "Idempotency-Key": key } : {} });
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, data);
  return data as T;
}

/** Fetch a protected file (e.g. a leaf photo) and return an object URL for <img src>. */
export async function blobUrl(path: string): Promise<string> {
  const r = await authorized(path);
  if (!r.ok) throw new ApiError(r.status, null);
  return URL.createObjectURL(await r.blob());
}
