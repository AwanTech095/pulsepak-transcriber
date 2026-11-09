import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'

const origin = 'http://127.0.0.1:4173'
const template = readFileSync('public/sw.js', 'utf8')
const key = (input: string | { url: string }) => new URL(typeof input === 'string' ? input : input.url, origin).href

function fixture() {
  type Row = { response: Response; headers: Headers }
  const stores = new Map<string, Map<string, Row>>()
  const files = new Map<string, { body: string; type: string }>()
  let offline = false, calls = 0
  const caches = {
    async keys() { return [...stores.keys()] },
    async delete(name: string) { return stores.delete(name) },
    async open(name: string) {
      if (!stores.has(name)) stores.set(name, new Map())
      const rows = stores.get(name)!
      return {
        async put(input: string | Request, response: Response) {
          rows.set(key(input), { response: response.clone(), headers: new Headers(typeof input === 'string' ? undefined : input.headers) })
        },
        async match(input: string | Request, options: { ignoreVary?: boolean } = {}) {
          const row = rows.get(key(input))
          if (!row) return undefined
          const headers = new Headers(typeof input === 'string' ? undefined : input.headers)
          if (!options.ignoreVary && row.response.headers.get('Vary') === 'Origin' && row.headers.get('Origin') !== headers.get('Origin')) return undefined
          return row.response.clone()
        },
      }
    },
  }
  function build(id: string) {
    const css = `/assets/style-${id}.css`, js = `/assets/app-${id}.js`
    const urls = ['/', css, js, '/assets/font.ttf', '/assets/logo.png', '/manifest.webmanifest']
    files.set('/', { body: `<script src="${js}"></script><link href="${css}" rel="stylesheet">`, type: 'text/html' })
    files.set(css, { body: 'body{background:navy}', type: 'text/css' })
    files.set(js, { body: '/* app */', type: 'application/javascript' })
    files.set('/assets/font.ttf', { body: 'font', type: 'font/ttf' })
    files.set('/assets/logo.png', { body: 'logo', type: 'image/png' })
    files.set('/manifest.webmanifest', { body: '{}', type: 'application/manifest+json' })
    const handlers: Record<string, (event: any) => void> = {}
    let activated = false
    const script = template.replace('__PULSEPAK_BUILD_ID__', id).replace('__PULSEPAK_PRECACHE__', JSON.stringify(urls))
    vm.runInNewContext(script, { caches, URL, Request, Response, Set,
      fetch: async (request: string | Request) => {
        calls++
        if (offline) throw new Error('Offline')
        const file = files.get(new URL(key(request)).pathname)
        return new Response(file?.body ?? 'missing', { status: file ? 200 : 404,
          headers: { 'Content-Type': file?.type ?? 'text/plain', Vary: 'Origin' } })
      },
      self: { location: { origin }, clients: { claim: async () => {} },
        skipWaiting: async () => { activated = true },
        addEventListener: (type: string, handler: (event: any) => void) => { handlers[type] = handler } },
    })
    async function run(type: string, fields = {}) {
      const waits: Promise<unknown>[] = []
      handlers[type]({ ...fields, waitUntil: (promise: Promise<unknown>) => waits.push(promise) })
      await Promise.all(waits)
    }
    return { css, js, urls, run, activated: () => activated,
      async request(path: string, mode = 'cors', method = 'GET') {
        let result: Promise<Response> | undefined
        handlers.fetch({ request: { url: key(path), method, mode, headers: new Headers({ Origin: origin }) },
          respondWith: (promise: Promise<Response>) => { result = promise } })
        return result ? await result : undefined
      },
      async ready() {
        let result: { offlineReady: boolean } | undefined
        await run('message', { data: { type: 'PULSEPAK_OFFLINE_STATUS' }, ports: [{ postMessage: (data: { offlineReady: boolean }) => { result = data } }] })
        return result!.offlineReady
      },
    }
  }
  return { build, files, stores, caches, setOffline: () => { offline = true }, calls: () => calls }
}

test('offline reload retains complete CSS/JS/font/logo despite Vary Origin differences', async () => {
  const f = fixture(), worker = f.build('a')
  await worker.run('install'); await worker.run('activate'); f.setOffline()
  const before = f.calls()
  assert.match(await (await worker.request('/#reviews', 'navigate'))!.text(), /style-a.css/)
  for (const path of worker.urls.slice(1)) assert.equal((await worker.request(path))!.status, 200)
  assert.equal(f.calls(), before, 'cached public assets must not depend on network')
  assert.equal(await worker.ready(), true)
})

test('online newer HTML cannot replace cached release without its matching assets', async () => {
  const f = fixture(), old = f.build('a')
  await old.run('install'); f.build('b') // Server publishes a newer build.
  assert.match(await (await old.request('/', 'navigate'))!.text(), /style-a.css/)
  f.setOffline()
  assert.match(await (await old.request('/', 'navigate'))!.text(), /style-a.css/)
  assert.equal((await old.request(old.css))!.status, 200)
})

test('missing stylesheet fails new installation and preserves prior complete shell', async () => {
  const f = fixture(), old = f.build('a'); await old.run('install')
  const next = f.build('b'); f.files.delete(next.css)
  await assert.rejects(next.run('install'), /Offline asset unavailable/)
  assert.equal(next.activated(), false)
  assert.equal(f.stores.has('pulsepak-shell-b'), false)
  assert.equal(await old.ready(), true)
})

test('HTML fallback posing as CSS cannot be cached as a valid stylesheet', async () => {
  const f = fixture(), worker = f.build('a')
  f.files.set(worker.css, { body: '<html>fallback</html>', type: 'text/html' })
  await assert.rejects(worker.run('install'), /Offline asset unavailable/)
  assert.equal(worker.activated(), false)
})

test('racing build with mismatched HTML fails installation before activation', async () => {
  const f = fixture(), first = f.build('a'); f.build('b')
  await assert.rejects(first.run('install'), /HTML does not match/)
  assert.equal(first.activated(), false)
})

test('readiness reports missing design assets instead of false offline-ready', async () => {
  const f = fixture(), worker = f.build('a'); await worker.run('install')
  f.stores.get('pulsepak-shell-a')!.delete(key(worker.css))
  assert.equal(await worker.ready(), false)
})

test('API calls, POST and unknown paths are not handled or cached', async () => {
  const f = fixture(), worker = f.build('a'); await worker.run('install')
  for (const path of ['/api/config', '/api/jobs', '/api', '/sw.js']) assert.equal(await worker.request(path), undefined)
  assert.equal(await worker.request('/', 'cors'), undefined)
  assert.equal(await worker.request('/api/recordings/test', 'cors', 'POST'), undefined)
})

test('activation bounds own cache history and supports an older tab without touching unrelated cache', async () => {
  const f = fixture(); await f.caches.open('unrelated-cache')
  let worker = f.build('a'); await worker.run('install')
  const firstCSS = worker.css
  for (const id of ['b', 'c']) { worker = f.build(id); await worker.run('install'); await worker.run('activate') }
  f.setOffline()
  assert.equal((await worker.request(firstCSS))!.status, 200)
  assert.equal(f.stores.has('unrelated-cache'), true)
  assert.equal((await f.caches.keys()).filter(name => name.startsWith('pulsepak-shell-')).length, 3)
})
