// Voice service worker: makes the app installable and opens it instantly.
// The app shell comes from the network when the server is reachable (so updates show up
// at once) and from the cache otherwise. The API, WebSocket and certificate are never cached.
const CACHE = "voice-v2";
const SHELL = [
  "/", "/static/app.js", "/static/style.css", "/static/worklet.js", "/manifest.webmanifest",
  "/static/icon-192.png", "/static/icon-512.png", "/static/apple-touch-icon.png",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname === "/ws" || url.pathname === "/ca.crt") return;
  e.respondWith(
    fetch(e.request)
      .then((res) => {
        if (res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(e.request, copy));
        }
        return res;
      })
      .catch(() => caches.match(e.request)),
  );
});
