// Build template. scripts/build-sw.mjs supplies the exact release and file list.
const CACHE_PREFIX = 'pulsepak-shell-'
const CACHE = CACHE_PREFIX + '__PULSEPAK_BUILD_ID__'
const PRECACHE_URLS = __PULSEPAK_PRECACHE__
const known = new Set(PRECACHE_URLS)
const absolute = path => new URL(path, self.location.origin).href

function usable(response, path) {
  if (!response || !response.ok) return false
  const type = (response.headers.get('Content-Type') || '').toLowerCase()
  if (path === '/') return type.includes('text/html')
  if (path.endsWith('.css')) return type.includes('text/css')
  if (path.endsWith('.js')) return /javascript|ecmascript/.test(type)
  return !type.includes('text/html')
}

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    try {
      const resources = await Promise.all(PRECACHE_URLS.map(async path => {
        const response = await fetch(new Request(absolute(path), { cache: 'reload' }))
        if (!usable(response, path)) throw new Error(`Offline asset unavailable: ${path}`)
        return { path, response }
      }))
      const html = await resources.find(item => item.path === '/').response.clone().text()
      const links = [...html.matchAll(/(?:src|href)="(\/assets\/[^\"]+)"/g)].map(item => item[1])
      if (!links.some(path => path.endsWith('.css')) || !links.some(path => path.endsWith('.js')) || links.some(path => !known.has(path))) {
        throw new Error('HTML does not match this offline build.')
      }
      const cache = await caches.open(CACHE)
      await Promise.all(resources.map(({ path, response }) => cache.put(absolute(path), response)))
      // Never activate a partially downloaded release.
      await self.skipWaiting()
    } catch (error) {
      await caches.delete(CACHE)
      throw error
    }
  })())
})

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const older = (await caches.keys()).filter(key => key.startsWith(CACHE_PREFIX) && key !== CACHE)
    // Keep two previous releases for already-open tabs using their hashed files.
    await Promise.all(older.slice(0, Math.max(0, older.length - 2)).map(key => caches.delete(key)))
    await self.clients.claim()
  })())
})

async function cachedAsset(request, path) {
  const names = [CACHE, ...(await caches.keys()).filter(key => key.startsWith(CACHE_PREFIX) && key !== CACHE).reverse()]
  for (const name of names) {
    const cache = await caches.open(name)
    // Public immutable files only: crossorigin Origin/Vary differences must not
    // hide cached styles/fonts. Never apply this to API or patient data.
    const response = await cache.match(absolute(path), { ignoreVary: true })
    if (usable(response, path)) return response
  }
  const response = await fetch(request)
  if (!usable(response, path)) return Response.error()
  if (known.has(path)) {
    const cache = await caches.open(CACHE)
    await cache.put(absolute(path), response.clone()).catch(() => undefined)
  }
  return response
}

self.addEventListener('fetch', event => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.pathname === '/api' || url.pathname.startsWith('/api/')) return
  if (request.mode === 'navigate') {
    event.respondWith((async () => {
      const cache = await caches.open(CACHE)
      const page = await cache.match(absolute('/'), { ignoreVary: true })
      // Updating HTML separately would mix it with old/missing CSS and scripts.
      return page || fetch(request)
    })())
  } else if ((known.has(url.pathname) && url.pathname !== '/') || url.pathname.startsWith('/assets/')) {
    event.respondWith(cachedAsset(request, url.pathname).catch(() => Response.error()))
  }
})

self.addEventListener('message', event => {
  if (event.data?.type !== 'PULSEPAK_OFFLINE_STATUS' || !event.ports?.[0]) return
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE)
    const present = await Promise.all(PRECACHE_URLS.map(async path => usable(await cache.match(absolute(path), { ignoreVary: true }), path)))
    event.ports[0].postMessage({ offlineReady: present.every(Boolean), build: CACHE })
  })())
})
