// Opens the field pages (daily log, tasks, harvests, expenses) when there is no internet.
// It keeps page shells and scripts only. They hold no farm data: that is in the page's own
// storage (src/lib/saved.ts) and is removed at sign-out. The API is never touched here.
// Every build has its own cache, and starting a new one deletes the old (see OfflineBar.tsx).
const CACHE = "krishios-pages-" + new URL(location.href).searchParams.get("v");
const FIELD = /^\/farms(\/\d+(\/(activities|tasks|harvests|expenses|vision|weather))?)?\/?$/;
const isPage = (url) => FIELD.test(url.pathname) || url.pathname === "/login";
const WAIT_MS = 6000; // a very weak signal counts as none

const NO_INTERNET = "/offline.html"; // for every other page

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.add(new Request(NO_INTERNET, { cache: "reload" }))).then(() => self.skipWaiting()));
});
async function removeOld() {
  for (const name of await caches.keys()) if (name.startsWith("krishios-") && name !== CACHE) await caches.delete(name);
}

self.addEventListener("activate", (e) =>
  e.waitUntil(
    (async () => {
      await removeOld();
      await self.clients.claim();
    })(),
  ),
);

/** The cache made at install. Once a newer version has deleted it, this one must not make it again. */
const own = async () => ((await caches.has(CACHE)) ? caches.open(CACHE) : null);

/** Save a page together with the scripts, styles and fonts it names. */
async function keep(path, response) {
  const cache = await own();
  if (!cache) return;
  const html = await response.clone().text();
  await cache.put(path, response);
  const files = new Set(html.match(/\/_next\/static\/[^"'\\\s)<>]+/g) ?? []);
  await Promise.all(
    [...files].map(async (f) => {
      if (await cache.match(f)) return;
      const r = await fetch(f).catch(() => null);
      if (r?.ok) await cache.put(f, r);
    }),
  );
}

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname.startsWith("/_next/static/")) {
    // The file name changes when the content does.
    e.respondWith(
      (async () => {
        const saved = await caches.match(e.request, { ignoreVary: true });
        if (saved) return saved;
        const r = await fetch(e.request);
        if (r.ok) {
          const copy = r.clone();
          e.waitUntil(own().then((c) => c?.put(e.request, copy)));
        }
        return r;
      })(),
    );
  } else if (e.request.mode === "navigate" && isPage(url)) {
    e.respondWith(
      (async () => {
        const saved = await caches.match(url.pathname, { ignoreVary: true });
        try {
          const r = await fetch(e.request, saved ? { signal: AbortSignal.timeout(WAIT_MS) } : undefined);
          if (r.ok) e.waitUntil(keep(url.pathname, r.clone()));
          return r;
        } catch (err) {
          const other = saved ?? (await caches.match(NO_INTERNET));
          if (other) return other;
          throw err;
        }
      })(),
    );
  } else if (e.request.mode === "navigate") {
    e.respondWith(
      fetch(e.request).catch(async (err) => {
        const other = await caches.match(NO_INTERNET);
        if (other) return other;
        throw err;
      }),
    );
  }
});

// The website names the pages to have ready before the first trip to the field.
self.addEventListener("message", (e) => {
  if (e.data?.type !== "keep") return;
  e.waitUntil(
    Promise.all(
      e.data.paths
        .filter((p) => FIELD.test(p))
        .map(async (p) => {
          const r = await fetch(p).catch(() => null);
          if (r?.ok) await keep(p, r);
        }),
      // The version before may have been saving a file while this one took over.
    ).then(async () => (self.registration.active?.scriptURL === location.href ? removeOld() : undefined)),
  );
});

// Alerts while KrishiOS is closed (backend/advisor/push.py). Several about one farm become one, with a count.
self.addEventListener("push", (e) => {
  if (!e.data) return;
  const m = e.data.json();
  e.waitUntil(
    (async () => {
      const [old] = await self.registration.getNotifications({ tag: m.group });
      const n = (old?.data.n ?? 0) + 1;
      await self.registration.showNotification(old?.title ?? m.title, {
        body: n > 1 ? `${m.body} · +${n - 1}` : m.body,
        tag: m.group,
        renotify: !!old && Date.now() - old.timestamp > 600_000, // one sound for a group, not one each
        icon: "/icon-192.png",
        data: { n, link: n > 1 ? m.home : m.link },
      });
    })(),
  );
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = new URL(e.notification.data.link, location.origin);
  if (url.origin !== location.origin) return;
  e.waitUntil(
    (async () => {
      const [open] = await self.clients.matchAll({ type: "window" });
      if (!open) return self.clients.openWindow(url.href);
      await open.focus();
      return open.navigate(url.href);
    })(),
  );
});
