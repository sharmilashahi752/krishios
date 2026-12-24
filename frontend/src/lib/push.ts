// Alerts on this device while KrishiOS is closed (backend/advisor/push.py, public/sw.js).
import { api, del, post } from "./api";
import { getLang } from "./i18n";

export type PushState = "on" | "off" | "blocked" | "home-screen" | "unsupported";

const toBytes = (key: string) => Uint8Array.from(atob(key.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));

async function registration() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) return null;
  // On the very first visit it is still starting, and a browser refuses to sign up before it runs.
  return (await navigator.serviceWorker.getRegistration()) ? navigator.serviceWorker.ready : null;
}

const current = async () => (await (await registration())?.pushManager.getSubscription()) ?? null;

export async function pushState(): Promise<PushState> {
  // An iPhone allows alerts only for a site opened from its home screen.
  const iphone = /iPhone|iPad/.test(navigator.userAgent) && !matchMedia("(display-mode: standalone)").matches;
  if (!(await registration())) return iphone ? "home-screen" : "unsupported";
  if (Notification.permission === "denied") return "blocked";
  return (await current()) && Notification.permission === "granted" ? "on" : "off";
}

async function send(sub: PushSubscription, hello = false) {
  const { endpoint, keys } = sub.toJSON();
  return post<{ sent: boolean | null }>("/push/", { endpoint, p256dh: keys?.p256dh, auth: keys?.auth, lang: getLang(), hello });
}

async function subscribe(key: string) {
  const r = await registration();
  if (!r) throw new Error("no service worker");
  return r.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: toBytes(key) });
}

/** Call from a click: the browser asks the person first. True when the first alert was sent. */
export async function turnOn(): Promise<boolean> {
  if ((await Notification.requestPermission()) !== "granted") return false;
  await (await current())?.unsubscribe(); // it may belong to an older key
  const { key } = await api<{ key: string }>("/push/");
  const sub = await subscribe(key);
  try {
    return !!(await send(sub, true)).sent;
  } catch (e) {
    await sub.unsubscribe();
    throw e;
  }
}

export async function turnOff() {
  const sub = await current();
  if (!sub) return;
  await sub.unsubscribe();
  await del("/push/", { endpoint: sub.endpoint }).catch(() => {}); // the server forgets it at the next alert
}

/** The next person on this phone must not get the alerts of the one who signs out. */
export async function stopOnSignOut() {
  const slow = new Promise((r) => setTimeout(r, 3000)); // signing out must not hang without internet
  await Promise.race([current().then((s) => s?.unsubscribe()).catch(() => {}), slow]);
}

let told = "";
/** Tell the server who uses this device now, and in which language. */
export async function keepPush(user: number) {
  const now = `${user} ${getLang()}`;
  if (told === now) return;
  try {
    let sub = await current();
    if (!sub || Notification.permission !== "granted") return;
    told = now;
    const { key } = await api<{ key: string }>("/push/");
    const old = new Uint8Array(sub.options.applicationServerKey ?? new ArrayBuffer(0));
    if (toBytes(key).join() !== old.join()) {
      await sub.unsubscribe();
      sub = await subscribe(key);
    }
    await send(sub);
  } catch {
    told = ""; // again with the next page
  }
}
