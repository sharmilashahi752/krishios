// Records made without internet wait on this phone and are sent when it is back.
import { useSyncExternalStore } from "react";

import { api, ApiError, connection } from "./api";

const QUEUE = "krishios.waiting";

export interface Waiting {
  /** Sent with the record, so the server saves it once even if we have to send it twice. */
  key: string;
  user: number;
  path: string;
  method: "POST" | "PATCH";
  body: Record<string, unknown>;
  label: string;
  /** Why the server refused it; then a person has to decide. */
  refused?: string;
}

const WAIT_MS = 15_000; // with a weak signal, better keep the record than keep the farmer waiting
const NONE: Waiting[] = [];
let owner: number | null = null;
let cached: { text: string | null; rows: Waiting[] } = { text: null, rows: NONE };
const listeners = new Set<() => void>();
const sentListeners = new Set<() => void>();

function all(): Waiting[] {
  const text = localStorage.getItem(QUEUE);
  if (text !== cached.text) cached = { text, rows: text ? JSON.parse(text) : NONE };
  return cached.rows;
}

function store(rows: Waiting[]) {
  localStorage.setItem(QUEUE, JSON.stringify(rows)); // throws when storage is full, and the form then says so
  mine = null;
  listeners.forEach((l) => l());
}

let mine: { from: Waiting[]; owner: number | null; rows: Waiting[] } | null = null;
/** What the signed-in person still has to send. Other people's records wait for them. */
function ours(): Waiting[] {
  const from = all();
  if (!mine || mine.from !== from || mine.owner !== owner) {
    const rows = from.filter((w) => w.user === owner);
    mine = { from, owner, rows: rows.length ? rows : NONE };
  }
  return mine.rows;
}

export function setOwner(user: number | null) {
  owner = user;
  listeners.forEach((l) => l());
  if (user !== null) sendWaiting();
}

export const waitingCount = () => ours().length;

export function useWaiting() {
  return useSyncExternalStore(
    (run) => {
      const other = (e: StorageEvent) => e.key === QUEUE && run();
      listeners.add(run);
      window.addEventListener("storage", other);
      return () => {
        listeners.delete(run);
        window.removeEventListener("storage", other);
      };
    },
    ours,
    () => NONE,
  );
}

/** Runs after waiting records were sent, so lists can load again. */
export function onSent(run: () => void) {
  sentListeners.add(run);
  return () => void sentListeners.delete(run);
}

const transmit = (w: Waiting) => api(w.path, { method: w.method, body: w.body, key: w.key, waitMs: WAIT_MS });
const noAnswer = (e: unknown) => e instanceof ApiError && (e.status === 0 || e.status >= 500);

/** Save now, or keep the record on this phone if the server cannot be reached. */
export async function saveOrWait(method: Waiting["method"], path: string, body: Record<string, unknown>, label: string) {
  const w: Waiting = { key: crypto.randomUUID(), user: owner!, path, method, body, label };
  // A change must not overtake an earlier one to the same record.
  if (!ours().some((o) => o.path === path && o.method === "PATCH" && method === "PATCH")) {
    try {
      return await transmit(w);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 0)) throw e;
    }
  }
  store([...all(), w]);
}

let sending = false;

export async function sendWaiting() {
  if (sending || !ours().length) return;
  sending = true;
  let sent = false;
  const run = async () => {
    for (const w of ours()) {
      if (w.refused) continue;
      try {
        await transmit(w);
        store(all().filter((x) => x.key !== w.key));
        sent = true;
      } catch (e) {
        if (noAnswer(e) || !(e instanceof ApiError) || e.status === 401) break;
        store(all().map((x) => (x.key === w.key ? { ...x, refused: (e as Error).message } : x)));
      }
    }
  };
  try {
    // Two open tabs must not send the same records side by side.
    await (navigator.locks ? navigator.locks.request(QUEUE, run) : run());
  } finally {
    sending = false;
    if (sent) sentListeners.forEach((l) => l());
  }
}

export function removeWaiting(key: string) {
  store(all().filter((w) => w.key !== key));
}

export function tryAgain(key: string) {
  store(all().map((w) => (w.key === key ? { ...w, refused: undefined } : w)));
  return sendWaiting();
}

/** Changes to a record that are not on the server yet. */
export function changesTo(path: string, rows: Waiting[]): Record<string, unknown> {
  return Object.assign({}, ...rows.filter((w) => w.method === "PATCH" && w.path === path && !w.refused).map((w) => w.body));
}

/** Null when online, else since when the page shows saved copies (or 0 if none). */
export const useOffline = () => useSyncExternalStore(connection.listen, connection.offlineSince, () => null);
