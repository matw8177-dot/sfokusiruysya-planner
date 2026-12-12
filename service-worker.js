const CACHE_NAME = 'sfokusiruysya-pwa-v40';
const APP_FILES = [
  './',
  './index.html',
  './manifest.webmanifest',
  './themes/liquid-glass.css',
  './themes/black-luxury.css',
  './themes/soft-aesthetic.css',
  './themes/soft-aesthetic/books.webp',
  './themes/soft-aesthetic/cat.webp',
  './themes/soft-aesthetic/clock.webp',
  './themes/soft-aesthetic/desk.webp',
  './themes/soft-aesthetic/layers.svg',
  './themes/soft-aesthetic/leaf.svg',
  './themes/soft-aesthetic/sprig-1.svg',
  './themes/soft-aesthetic/sprig-2.svg',
  './themes/soft-aesthetic/sprig-3.svg',
  './themes/soft-aesthetic/sprig-4.svg',
  './themes/soft-aesthetic/sun-shadows.svg',
  './themes/neon-pro.css',
  './themes/neon-pro/brain.svg',
  './themes/neon-pro/crystal.svg',
  './themes/neon-pro/cubes.svg',
  './themes/neon-pro/platform.svg',
  './themes/neon-pro/reactor-energy.svg',
  './themes/neon-pro/reactor.svg',
  './themes/neon-pro/stat-corner.svg',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/apple-touch-icon.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_FILES.map(path => new Request(path, { cache:'reload' })))));
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.filter((key) => key.startsWith('sfokusiruysya-pwa-') && key !== CACHE_NAME)
        .map((key) => caches.delete(key))
    )).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin) return;

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request, { cache:'no-cache' }).then(async (response) => {
        if (response.ok) {
          try {
            const cache = await caches.open(CACHE_NAME);
            await cache.put('./index.html', response.clone());
          } catch (error) {
            console.warn('Не удалось обновить офлайн-копию.', error);
          }
        }
        return response;
      }).catch(async () => (await caches.open(CACHE_NAME)).match('./index.html'))
    );
    return;
  }

  event.respondWith(
    caches.match(request).then((cached) => cached || fetch(request).then((response) => {
      if (response.ok) caches.open(CACHE_NAME).then((cache) => cache.put(request, response.clone()));
      return response;
    }))
  );
});
