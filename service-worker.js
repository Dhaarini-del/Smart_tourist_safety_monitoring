// Path: static/js/service-worker.js

const CACHE_NAME = 'tourist-safety-v1';

// List of files to cache when the service worker is installed
const CACHED_ASSETS = [
    // Core HTML pages
    '/',
    '/map_tourist',
    '/incident_report',
    // Core JS files
    '/static/js/main.js',
    '/static/js/map_data_service.js',
    // Core CSS (or the custom style.css if you use it)
    '/static/css/style.css',
    // Manifest and icon placeholders
    '/static/manifest.json',
    '/static/images/icon-192.png',
    '/static/images/icon-512.png'
    // Note: Do NOT cache external resources like Google Maps API or Tailwind CDN
];

/**
 * 1. INSTALL Event: Caches all required static assets.
 */
self.addEventListener('install', (event) => {
    // Force the service worker to activate immediately
    self.skipWaiting();
    
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then((cache) => {
                console.log('[Service Worker] Caching app shell');
                return cache.addAll(CACHED_ASSETS);
            })
    );
});

/**
 * 2. ACTIVATE Event: Cleans up old caches.
 */
self.addEventListener('activate', (event) => {
    // Claim control of the clients (tabs) immediately
    event.waitUntil(self.clients.claim());

    event.waitUntil(
        caches.keys().then((keyList) => {
            return Promise.all(keyList.map((key) => {
                // Delete old caches
                if (key !== CACHE_NAME) {
                    console.log('[Service Worker] Removing old cache:', key);
                    return caches.delete(key);
                }
            }));
        })
    );
});


/**
 * 3. FETCH Event: Intercepts network requests and serves content from cache if available.
 */
self.addEventListener('fetch', (event) => {
    // We only cache GET requests
    if (event.request.method !== 'GET') return;
    
    // Strategy: Cache-first for all internal resources
    event.respondWith(
        caches.match(event.request)
            .then((response) => {
                // Cache hit - return response
                if (response) {
                    return response;
                }

                // Cache miss - fetch from network
                return fetch(event.request).catch(() => {
                    // Fallback for when the user is offline and the resource wasn't in the cache
                    // If you have a dedicated offline page, you would return it here.
                    // return caches.match('/offline.html');
                });
            })
    );
});