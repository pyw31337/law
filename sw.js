// 렛츠로 서비스 워커: HTML·JSON은 네트워크 우선(최신 데이터), 실패 시 캐시로 오프라인 대응.
const CACHE = 'lets-law-v6.1';
const SHELL = ['./', './index.html', './manifest.webmanifest', './icon.svg', './css/law.css', './css/renew.css', './js/law-common.js', './js/guide.js', './js/law.js', './data/guide.json'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => Promise.allSettled(SHELL.map(u => c.add(u)))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k.startsWith('lets-law-') && k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== self.location.origin) return;
  e.respondWith(
    fetch(req)
      .then(res => {
        if (res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then(c => c.put(req, copy));
        }
        return res;
      })
      .catch(() => caches.match(req).then(r => r || caches.match('./')))
  );
});
