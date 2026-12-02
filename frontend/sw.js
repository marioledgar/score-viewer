const CACHE_NAME = 'score-viewer-v4';
const ASSETS = [
  './',
  './index.html',
  './favicon.svg',
  './css/variables.css',
  './css/base.css',
  './css/layout.css',
  './css/components.css',
  './css/form.css',
  './css/viewer.css',
  './css/playlist.css',
  './css/share.css',
  './css/practice.css',
  './js/api.js',
  './js/app.js',
  './js/form.js',
  './js/grid.js',
  './js/openopus.js',
  './js/palette.js',
  './js/playlist.js',
  './js/practice.js',
  './js/search.js',
  './js/share.js',
  './js/shortcuts.js',
  './js/theme.js',
  './js/viewer.js',
  './manifest.json',
  './icons/icon-192.png',
  './icons/icon-512.png'
];

// Install Event
self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      // Use helper to ignore files that fail to load
      return cache.addAll(ASSETS).catch(err => {
        console.warn('Pre-cache warning: some assets could not be cached', err);
      });
    }).then(() => self.skipWaiting())
  );
});

// Activate Event
self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.map((key) => {
          if (key !== CACHE_NAME) {
            return caches.delete(key);
          }
        })
      );
    }).then(() => self.clients.claim())
  );
});

// Fetch Event
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  
  // Skip API calls, external resources, or non-GET requests
  if (url.pathname.startsWith('/api/') || e.request.method !== 'GET') {
    return;
  }
  
  e.respondWith(
    caches.match(e.request).then((cachedResponse) => {
      if (cachedResponse) {
        // Fetch new version in background (stale-while-revalidate)
        fetch(e.request).then((networkResponse) => {
          if (networkResponse.status === 200) {
            caches.open(CACHE_NAME).then((cache) => {
              cache.put(e.request, networkResponse);
            });
          }
        }).catch(() => {});
        return cachedResponse;
      }
      return fetch(e.request);
    })
  );
});
