/* Avirta service worker (served at /sw.js).
 *
 * Avirta is a live game: every page and every request must come from the
 * server, so nothing is cached here except one small "You are offline" page.
 * The worker only steps in when opening a page fails because there is no
 * connection; everything else goes straight to the network, untouched. */
var CACHE = 'avirta-offline-v1';
var OFFLINE_URL = '/offline';

self.addEventListener('install', function (event) {
  event.waitUntil(caches.open(CACHE).then(function (cache) {
    return cache.add(new Request(OFFLINE_URL, { cache: 'reload' }));
  }));
  self.skipWaiting();
});

self.addEventListener('activate', function (event) {
  event.waitUntil(caches.keys().then(function (names) {
    return Promise.all(names.filter(function (n) { return n !== CACHE; }).map(function (n) { return caches.delete(n); }));
  }).then(function () { return self.clients.claim(); }));
});

self.addEventListener('fetch', function (event) {
  if (event.request.mode !== 'navigate') return;      // scripts, polling, posts: never touched
  event.respondWith(fetch(event.request).catch(function () {
    return caches.match(OFFLINE_URL).then(function (page) { return page || Response.error(); });
  }));
});
