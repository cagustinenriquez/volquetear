// Service worker: caches ONLY the app shell.
// Never caches /api responses or map tiles: those requests are not intercepted.
// Bump CACHE_NAME when icons/manifest/Leaflet version change.
const CACHE_NAME = 'volquetear-shell-v1';

const SHELL = [
  '/',
  '/static/manifest.json',
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png',
  'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css',
  'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js',
];

// Key used to look a request up in SHELL: path for our origin, full URL otherwise.
function shellKey(url) {
  return url.origin === self.location.origin ? url.pathname : url.href;
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      // mode "cors" so Leaflet's integrity check works with the cached copy
      .then((cache) => cache.addAll(SHELL.map((url) => new Request(url, { mode: 'cors' }))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  // Remove caches from older versions.
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return; // POSTs go straight to the network

  const url = new URL(request.url);
  if (url.origin === self.location.origin && url.pathname.startsWith('/api/')) return; // never cache API

  // index.html: network-first, so a new deploy shows up right away.
  if (request.mode === 'navigate' || (url.origin === self.location.origin && url.pathname === '/')) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put('/', copy));
          }
          return response;
        })
        .catch(() => caches.match('/'))
    );
    return;
  }

  // Other shell files: cache-first. Anything else (tiles, etc.) is not touched.
  if (SHELL.includes(shellKey(url))) {
    event.respondWith(caches.match(request).then((cached) => cached || fetch(request)));
  }
});
