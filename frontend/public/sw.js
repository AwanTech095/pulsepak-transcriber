const CACHE = 'pulsepak-shell-v2'
self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE)
    const page = await fetch('/')
    await cache.put('/', page.clone())
    const html = await page.text()
    const assets = [...html.matchAll(/(?:src|href)="(\/assets\/[^\"]+)"/g)].map(match => match[1])
    await cache.addAll(assets)
    const nested = new Set(['/manifest.webmanifest'])
    for (const asset of assets) {
      if (!/\.(css|js)$/.test(asset)) continue
      const source = await (await cache.match(asset)).text()
      for (const match of source.matchAll(/\/assets\/[\w.-]+\.(?:png|svg|woff2?|ttf)/g)) nested.add(match[0])
    }
    await cache.addAll([...nested])
  })())
  self.skipWaiting()
})
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith('pulsepak-shell-') && key !== CACHE) await caches.delete(key)
    }
    await self.clients.claim()
  })())
})
self.addEventListener('fetch', event => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return
  event.respondWith(fetch(request).then(response => {
    if (response.ok) {
      const copy = response.clone()
      event.waitUntil(caches.open(CACHE).then(cache => cache.put(request, copy)).catch(() => undefined))
    }
    return response
  }).catch(() => caches.match(request).then(cached => cached || (request.mode === 'navigate' ? caches.match('/') : Response.error()))))
})
