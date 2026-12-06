// Service worker: keeps the whole calendar on the device so it opens without internet.
// build.py writes this into /sw.js with VERSION (hash of every saved file) and ASSETS filled in —
// a new VERSION makes browsers fetch the new files once and drop the old copy.
const VERSION = "ad85545f230d";
const CACHE = "cal-" + VERSION;
const ASSETS = ["/", "/index.html", "/manifest.webmanifest", "/icons/apple-touch-icon.png", "/icons/favicon-48.png", "/icons/icon-192.png", "/icons/icon-512.png", "/icons/icon-maskable-512.png", "/fonts/mukta-400-devanagari.woff2", "/fonts/mukta-400-latin.woff2", "/fonts/mukta-500-devanagari.woff2", "/fonts/mukta-500-latin.woff2", "/fonts/mukta-700-devanagari.woff2", "/fonts/mukta-700-latin.woff2", "/fonts/mukta-800-devanagari.woff2", "/fonts/mukta-800-latin.woff2", "/fonts/rozha-one-400-devanagari.woff2", "/fonts/rozha-one-400-latin.woff2"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(ASSETS.map(u => new Request(u, {cache: "reload"})))).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k.startsWith("cal-") && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", e => {
  const r = e.request;
  if (r.method !== "GET") return;                       // visitor log (POST /hit) goes straight out
  const u = new URL(r.url);
  if (u.origin !== location.origin || u.pathname.startsWith("/stats/")) return;
  if (r.mode === "navigate") {                          // the page itself (any #month / ?query)
    e.respondWith(caches.open(CACHE).then(c => c.match("/index.html")).then(hit => hit || fetch(r)));
    return;
  }
  e.respondWith(caches.open(CACHE).then(c => c.match(r, {ignoreSearch: true})).then(hit => hit || fetch(r)));
});
