// Steam Radar service worker: app shell cache, cover-art cache, Web Push.
const SHELL = "sr-shell-v1";
const IMAGES = "sr-img-v2";
const IMAGE_HOSTS = /(steamstatic\.com|epicgames\.com|unrealengine\.com)$/;
const MAX_IMAGES = 600;

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k !== SHELL && k !== IMAGES) await caches.delete(k);
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin === location.origin) {
    if (url.pathname.startsWith("/api/") || url.pathname === "/auth") return; // never cache data
    if (url.pathname.startsWith("/assets/") || url.pathname.startsWith("/fonts/") || url.pathname.startsWith("/icons/")) {
      e.respondWith(caches.open(SHELL).then(async (c) => (await c.match(req)) || fetch(req).then((r) => { if (r.ok) c.put(req, r.clone()); return r; })));
    } else if (req.mode === "navigate") {
      e.respondWith(fetch(req).then((r) => { const copy = r.clone(); caches.open(SHELL).then((c) => c.put("/", copy)); return r; })
        .catch(() => caches.match("/")));
    }
  } else if (IMAGE_HOSTS.test(url.hostname) && req.destination === "image") {
    // cover art: show the saved copy at once, refresh it quietly. Pictures loaded by <img> arrive as "opaque" responses
    // (ok is false for those), so they have to be kept too.
    e.respondWith(caches.open(IMAGES).then(async (c) => {
      const hit = await c.match(req);
      const net = fetch(req).then(async (r) => {
        if (r.ok || r.type === "opaque") {
          await c.put(req, r.clone());
          const keys = await c.keys();
          if (keys.length > MAX_IMAGES) for (const k of keys.slice(0, keys.length - MAX_IMAGES)) await c.delete(k);
        }
        return r;
      }).catch(() => hit);
      return hit || net;
    }));
  }
});

self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch { /* ignore malformed payloads */ }
  e.waitUntil(self.registration.showNotification(d.title || "STEAM RADAR ALERT", {
    body: d.body || "", icon: "/icons/icon-192.png", badge: "/icons/icon-192.png", data: { url: d.url }, tag: d.url,
  }));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = e.notification.data && e.notification.data.url;
  e.waitUntil(url ? clients.openWindow(url) : clients.openWindow("/#/watchlist"));
});
