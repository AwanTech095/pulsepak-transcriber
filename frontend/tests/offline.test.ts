import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { IDBFactory, IDBObjectStore } from 'fake-indexeddb'
import { getCaptureDraft, saveCaptureDraft, listPending, savePending, removePending, queueCaptureDraft,
  type CaptureDraft, type PendingRecording } from '../src/offline'
import { ApiError } from '../src/api'
import { flushPending, type SyncEvent } from '../src/sync'

beforeEach(() => { globalThis.indexedDB = new IDBFactory() })
const draft = (recordingId = crypto.randomUUID()): CaptureDraft => ({ id: 'current', recordingId,
  audio: new Blob(['synthetic-audio']), name: 'synthetic.wav', language: 'auto',
  durationSec: 1, consent: true, source: 'recorded' })
const pending = (d: CaptureDraft): PendingRecording => ({ id: d.recordingId!, audio: d.audio,
  name: d.name, language: d.language, createdAt: '2026-11-07T00:00:00Z' })
async function legacy(version: number, storeName: string, value: unknown) {
  const db = await new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open('pulsepak-pending-v1', version)
    request.onupgradeneeded = () => {
      request.result.createObjectStore('recordings', { keyPath: 'id' })
      if (version >= 2) request.result.createObjectStore('capture-drafts', { keyPath: 'id' })
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(storeName, 'readwrite'); tx.objectStore(storeName).put(value)
    tx.oncomplete = () => resolve(); tx.onerror = () => reject(tx.error)
  })
  db.close()
}

test('v1 database upgrade retains queued audio and original upload identity', async () => {
  const original = pending(draft())
  await legacy(1, 'recordings', original)
  assert.equal(await getCaptureDraft(), undefined)
  const items = await listPending()
  assert.equal(items.length, 1); assert.equal(items[0].id, original.id)
  assert.equal(await items[0].audio.text(), 'synthetic-audio')
})

test('completed draft audio and metadata survive closed connections and reopen', async () => {
  const original = draft()
  await saveCaptureDraft(original)
  const restored = await getCaptureDraft()
  assert.equal(restored?.recordingId, original.recordingId)
  assert.equal(restored?.consent, true); assert.equal(restored?.durationSec, 1)
  assert.equal(await restored?.audio.text(), 'synthetic-audio')
  assert.equal((await getCaptureDraft())?.recordingId, original.recordingId)
})

test('two legacy draft restorations allocate and retain one shared identity', async () => {
  const old = draft(); delete old.recordingId
  await legacy(2, 'capture-drafts', old)
  const [first, second] = await Promise.all([getCaptureDraft(), getCaptureDraft()])
  assert.ok(first?.recordingId)
  assert.equal(first.recordingId, second?.recordingId)
  assert.equal((await getCaptureDraft())?.recordingId, first.recordingId)
})

test('two queued submissions keep one identity, preserve bytes and do not overwrite', async () => {
  const original = draft(); await saveCaptureDraft(original)
  const item = pending(original)
  await Promise.all([queueCaptureDraft(item), queueCaptureDraft(item)])
  await assert.rejects(queueCaptureDraft({ ...item, audio: new Blob(['DIFFERENT-AUDIO']) }), /different audio or metadata/)
  const items = await listPending()
  assert.equal(items.length, 1); assert.equal(items[0].id, item.id)
  assert.equal(await items[0].audio.text(), 'synthetic-audio')
  assert.equal(await getCaptureDraft(), undefined)
})

test('a stale tab cannot requeue a draft after server receipt removed its queue item', async () => {
  const original = draft(); await saveCaptureDraft(original)
  const item = pending(original); await queueCaptureDraft(item); await removePending(item.id)
  await assert.rejects(queueCaptureDraft(item), /already sent or replaced/)
  assert.equal((await listPending()).length, 0)
})

test('different-tab draft cannot silently replace unsent audio; saving can retry later', async () => {
  const first = draft(), second = draft()
  await saveCaptureDraft(first)
  await assert.rejects(saveCaptureDraft(second), /Another unsent draft/)
  assert.equal((await getCaptureDraft())?.recordingId, first.recordingId)
  await queueCaptureDraft(pending(first)); await saveCaptureDraft(second)
  assert.equal((await getCaptureDraft())?.recordingId, second.recordingId)
})

test('queue transaction failure does not delete the durable draft', async () => {
  const original = draft(); await saveCaptureDraft(original)
  const put = IDBObjectStore.prototype.put
  try {
    IDBObjectStore.prototype.put = function(value, key) {
      if (this.name === 'recordings') throw new DOMException('Queue write failed', 'QuotaExceededError')
      return put.call(this, value, key)
    }
    await assert.rejects(queueCaptureDraft(pending(original)), /Queue write failed/)
  } finally { IDBObjectStore.prototype.put = put }
  assert.equal((await listPending()).length, 0)
  assert.equal((await getCaptureDraft())?.recordingId, original.recordingId)
})

test('quota failure rejects save, does not claim persistence and can be retried', async () => {
  const original = draft(), put = IDBObjectStore.prototype.put
  try {
    IDBObjectStore.prototype.put = () => { throw new DOMException('Storage full', 'QuotaExceededError') }
    await assert.rejects(saveCaptureDraft(original), /Storage full/)
  } finally { IDBObjectStore.prototype.put = put }
  assert.equal(await getCaptureDraft(), undefined)
  await saveCaptureDraft(original)
  assert.equal((await getCaptureDraft())?.recordingId, original.recordingId)
})

test('network failure retains queued bytes and retries the same identity after reconnect', async () => {
  const item = pending(draft()); await savePending(item)
  const ids: string[] = [], events: SyncEvent[] = []
  const deps = { list: listPending, remove: removePending, online: () => true,
    event: (event: SyncEvent) => events.push(event),
    upload: async (recording: PendingRecording) => { ids.push(recording.id); throw new Error('Lost connection') } }
  await flushPending(deps)
  assert.equal((await listPending()).length, 1)
  assert.deepEqual(events.map(event => event.kind), ['uploading', 'failed'])
  await flushPending({ ...deps, upload: async recording => { ids.push(recording.id); return { id: recording.id, status: 'processing' } } })
  assert.deepEqual(ids, [item.id, item.id]); assert.equal((await listPending()).length, 0)
})

test('wrong upload receipt cannot remove local recording', async () => {
  const item = pending(draft()); await savePending(item)
  await flushPending({ list: listPending, remove: removePending, online: () => true, event: () => {},
    upload: async () => ({ id: 'wrong-recording', status: 'queued' }) })
  assert.equal((await listPending())[0].id, item.id)
})

test('deleted-ID response clears only stale queued copy and does not generate a new ID', async () => {
  const item = pending(draft()); await savePending(item)
  const events: SyncEvent[] = []
  await flushPending({ list: listPending, remove: removePending, online: () => true,
    event: event => events.push(event), upload: async () => { throw new ApiError('Deleted', 410) } })
  assert.equal((await listPending()).length, 0)
  assert.deepEqual(events.map(event => event.kind), ['uploading', 'deleted'])
})

test('conflict keeps local audio and offline queue makes no upload request', async () => {
  const item = pending(draft()); await savePending(item)
  let calls = 0
  const deps = { list: listPending, remove: removePending, event: () => {}, online: () => true,
    upload: async () => { calls++; throw new ApiError('Different audio', 409) } }
  await flushPending(deps)
  assert.equal((await listPending()).length, 1)
  await flushPending({ ...deps, online: () => false }); assert.equal(calls, 1)
})
