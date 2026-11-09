import { useEffect, useState } from 'react'

type Status = 'preparing' | 'ready' | 'unavailable' | 'development'
let preparation: Promise<void> | undefined

function activated(worker: ServiceWorker) {
  return new Promise<void>((resolve, reject) => {
    let timer: ReturnType<typeof setTimeout>
    const done = () => { worker.removeEventListener('statechange', changed); clearTimeout(timer) }
    const changed = () => {
      if (worker.state === 'activated') { done(); resolve() }
      else if (worker.state === 'redundant') { done(); reject(new Error('Offline installation failed.')) }
    }
    timer = setTimeout(() => { done(); reject(new Error('Offline installation timed out.')) }, 20000)
    worker.addEventListener('statechange', changed); changed()
  })
}

function verify(worker: ServiceWorker) {
  return new Promise<void>((resolve, reject) => {
    const channel = new MessageChannel()
    const timer = setTimeout(() => { channel.port1.close(); reject(new Error('Offline cache is not ready.')) }, 4000)
    channel.port1.onmessage = event => {
      clearTimeout(timer); channel.port1.close()
      if (event.data?.offlineReady) resolve()
      else reject(new Error('Some offline assets are missing.'))
    }
    worker.postMessage({ type: 'PULSEPAK_OFFLINE_STATUS' }, [channel.port2])
  })
}

async function prepare() {
  let registration = await navigator.serviceWorker.getRegistration()
  try {
    registration = await navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' })
    if (registration.active && !registration.installing && !registration.waiting) await registration.update()
  } catch (error) { if (!registration?.active) throw error }
  const worker = registration?.installing ?? registration?.waiting ?? registration?.active
  if (!worker) throw new Error('Offline worker is unavailable.')
  await activated(worker)
  await verify(worker)
}

export function useOfflineShell(): Status {
  const production = import.meta.env.PROD
  const [status, setStatus] = useState<Status>(production ? 'preparing' : 'development')
  useEffect(() => {
    if (!production) return
    if (!('serviceWorker' in navigator)) { setStatus('unavailable'); return }
    let current = true
    let probe = 0
    const changed = () => {
      const worker = navigator.serviceWorker.controller
      const token = ++probe
      if (worker) verify(worker).then(() => { if (current && token === probe) setStatus('ready') }).catch(() => { if (current && token === probe) setStatus('unavailable') })
    }
    navigator.serviceWorker.addEventListener('controllerchange', changed)
    preparation ??= prepare()
    const initial = probe
    preparation.then(() => { if (current && initial === probe) setStatus('ready') }).catch(() => {
      preparation = undefined
      if (current && initial === probe) setStatus('unavailable')
    })
    return () => { current = false; navigator.serviceWorker.removeEventListener('controllerchange', changed) }
  }, [production])
  return status
}
