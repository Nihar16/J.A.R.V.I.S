// Jarvis as an installed app: this worker only steps in when the app window opens and Jarvis
// isn't running (or this computer can't reach him). Then it shows offline.html, which says how
// to start him, instead of the browser's own error page. Everything else, the dashboard's files,
// its chat and data/, always comes straight from Jarvis, so an update never mixes with old files.
var CACHE = 'jarvis-offline-2';
var KEEP = ['offline.html'];  // it carries its own picture and styles

self.addEventListener('install', function (e) {
  e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(KEEP) }).then(function () { return self.skipWaiting() }));
});

self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (names) {
    return Promise.all(names.filter(function (n) { return n !== CACHE }).map(function (n) { return caches.delete(n) }));
  }).then(function () { return self.clients.claim() }));
});

self.addEventListener('fetch', function (e) {
  if (e.request.mode !== 'navigate') return;  // the browser fetches it as usual
  e.respondWith(fetch(e.request).catch(function () {
    return caches.match('offline.html', { ignoreSearch: true }).then(function (r) { return r || Response.error() });
  }));
});
