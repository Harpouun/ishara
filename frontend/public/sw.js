// Offline support for the counter app. Bump VERSION whenever this file's caching rules change.
// Only static files and the public context/phrase lists are cached. Translations, speech, clips and
// anything else that can carry what a person said are never stored (CLAUDE_DOCS/security.md).
const VERSION = "ishara-v1";
const SHELL = ["/", "/conversation/", "/manifest.webmanifest", "/icon.svg"];
const PUBLIC_API = /\/api\/v1\/(contexts|phrases\/[a-z_]+)$/;

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(VERSION).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);

  if (PUBLIC_API.test(url.pathname)) {
    event.respondWith(networkFirst(request));
    return;
  }
  if (url.origin !== self.location.origin) return;

  if (url.pathname.startsWith("/_next/static/")) {
    event.respondWith(cacheFirst(request));
  } else if (request.mode === "navigate") {
    event.respondWith(networkFirst(request, url.pathname.startsWith("/conversation") ? "/conversation/" : "/"));
  }
});

async function cacheFirst(request) {
  const cached = await caches.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (response.ok) (await caches.open(VERSION)).put(request, response.clone());
  return response;
}

async function networkFirst(request, fallbackPath) {
  try {
    const response = await fetch(request);
    if (response.ok) (await caches.open(VERSION)).put(request, response.clone());
    return response;
  } catch (error) {
    const cached = (await caches.match(request)) || (fallbackPath && (await caches.match(fallbackPath)));
    if (cached) return cached;
    throw error;
  }
}
