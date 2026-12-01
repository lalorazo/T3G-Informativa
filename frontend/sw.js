const CACHE_NAME = 't3g-argosvision-v1';
const CORE_ASSETS = [
    '/',
    '/index.html',
    '/css/style.css',
    '/js/main.js',
    '/js/api.js',
    '/manifest.json'
];

// INSTALL: cachea lo que exista, sin romper si falta algo
self.addEventListener('install', event => {
    event.waitUntil(
        caches.open(CACHE_NAME).then(cache =>
            Promise.all(
                CORE_ASSETS.map(url =>
                    cache.add(url).catch(err => console.warn('⚠️ No cacheado:', url))
                )
            )
        ).then(() => self.skipWaiting())
    );
});

// ACTIVATE: limpia versiones viejas
self.addEventListener('activate', event => {
    event.waitUntil(
        caches.keys().then(keys =>
            Promise.all(
                keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k))
            )
        ).then(() => self.clients.claim())
    );
});

// FETCH: estrategia según tipo de petición
self.addEventListener('fetch', event => {
    const { request } = event;
    const url = new URL(request.url);

    if (request.method !== 'GET') return;

    // API → Network First (datos frescos)
    if (url.pathname.startsWith('/api/')) {
        event.respondWith(networkFirst(request, 5000));
        return;
    }

    // HTML → Network First con fallback
    if (request.mode === 'navigate') {
        event.respondWith(
            fetch(request)
                .then(res => {
                    const copy = res.clone();
                    caches.open(CACHE_NAME).then(c => c.put(request, copy));
                    return res;
                })
                .catch(() => caches.match(request).then(r => r || caches.match('/index.html')))
        );
        return;
    }

    // Assets → Cache First
    event.respondWith(
        caches.match(request).then(cached => cached || fetch(request).then(res => {
            const copy = res.clone();
            caches.open(CACHE_NAME).then(c => c.put(request, copy));
            return res;
        }).catch(() => cached))
    );
});

async function networkFirst(request, timeoutMs) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);

    try {
        const res = await fetch(request, { signal: controller.signal });
        clearTimeout(timer);
        const copy = res.clone();
        caches.open(CACHE_NAME).then(c => c.put(request, copy));
        return res;
    } catch (err) {
        clearTimeout(timer);
        const cached = await caches.match(request);
        if (cached) return cached;

        return new Response(
            JSON.stringify({ error: 'offline', message: 'Sin conexión al servidor' }),
            { status: 503, headers: { 'Content-Type': 'application/json' } }
        );
    }
}