export type PendingRecording = {
  id: string
  name: string
  language: string
  createdAt: string
  audio: Blob
  audioSha256?: string
}

const DB_NAME = 'pulsepak-pending-v1'
const STORE = 'recordings'
const DRAFTS = 'capture-drafts'
export type CaptureDraft = {
  id: 'current'; audio: Blob; name: string; language: string;
  durationSec: number | null; source: 'recorded' | 'uploaded'; consent: boolean; recordingId?: string
}

function database(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 2)
    let blocked = false
    request.onupgradeneeded = () => {
      if (!request.result.objectStoreNames.contains(STORE)) request.result.createObjectStore(STORE, { keyPath: 'id' })
      if (!request.result.objectStoreNames.contains(DRAFTS)) request.result.createObjectStore(DRAFTS, { keyPath: 'id' })
    }
    request.onsuccess = () => {
      if (blocked) { request.result.close(); return }
      request.result.onversionchange = () => request.result.close()
      resolve(request.result)
    }
    request.onblocked = () => { blocked = true; reject(new Error('Close older PulsePak tabs so local recordings can be opened.')) }
    request.onerror = () => reject(request.error)
  })
}

async function transact<T>(mode: IDBTransactionMode, action: (store: IDBObjectStore) => IDBRequest<T>, storeName = STORE): Promise<T> {
  const db = await database()
  try {
    return await new Promise<T>((resolve, reject) => {
      const tx = db.transaction(storeName, mode)
      const request = action(tx.objectStore(storeName))
      let result: T
      request.onsuccess = () => { result = request.result }
      request.onerror = () => reject(request.error)
      tx.onerror = () => reject(tx.error)
      tx.onabort = () => reject(tx.error ?? new Error('Device storage transaction was interrupted.'))
      tx.oncomplete = () => resolve(result)
    })
  } finally {
    db.close()
  }
}

export const savePending = (item: PendingRecording) => transact('readwrite', store => store.put(item))
export const listPending = () => transact<PendingRecording[]>('readonly', store => store.getAll())
export const removePending = (id: string) => transact('readwrite', store => store.delete(id))
// Allocate the upload identity under the same transaction as the legacy draft
// read. Two restored tabs must receive the same identity, including v2 drafts.
export async function getCaptureDraft(): Promise<CaptureDraft | undefined> {
  const db = await database()
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(DRAFTS, 'readwrite')
      const store = tx.objectStore(DRAFTS)
      const request = store.get('current')
      let draft: CaptureDraft | undefined
      request.onsuccess = () => {
        try {
          draft = request.result
          if (draft && !draft.recordingId) { draft.recordingId = crypto.randomUUID(); store.put(draft) }
        } catch (err) { reject(err); tx.abort() }
      }
      tx.oncomplete = () => resolve(draft)
      tx.onerror = () => reject(tx.error)
      tx.onabort = () => reject(tx.error ?? new Error('Draft restoration was interrupted.'))
    })
  } finally { db.close() }
}
export async function saveCaptureDraft(draft: CaptureDraft) {
  const identified = { ...draft, recordingId: draft.recordingId ?? crypto.randomUUID() }
  const db = await database()
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(DRAFTS, 'readwrite')
      const store = tx.objectStore(DRAFTS)
      const request = store.get('current')
      request.onsuccess = () => {
        try {
          const current: CaptureDraft | undefined = request.result
          if (current && current.recordingId !== identified.recordingId) {
            reject(new Error('Another unsent draft exists in a different tab. Send or discard it there, then retry saving this recording.'))
            tx.abort(); return
          }
          store.put(identified)
        } catch (err) { reject(err); tx.abort() }
      }
      tx.oncomplete = () => resolve()
      tx.onerror = () => reject(tx.error)
      tx.onabort = () => reject(tx.error ?? new Error('Draft save was interrupted.'))
    })
    return identified
  } finally { db.close() }
}
export const removeCaptureDraft = () => transact('readwrite', store => store.delete('current'), DRAFTS)
export async function queueCaptureDraft(item: PendingRecording) {
  const digest = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', await item.audio.arrayBuffer())),
    byte => byte.toString(16).padStart(2, '0')).join('')
  const db = await database()
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction([STORE, DRAFTS], 'readwrite')
      const recordings = tx.objectStore(STORE)
      const drafts = tx.objectStore(DRAFTS)
      const queued = recordings.get(item.id)
      queued.onsuccess = () => {
        if (queued.result) {
          const existing: PendingRecording = queued.result
          if (existing.audioSha256 !== digest || existing.name !== item.name || existing.language !== item.language) {
            reject(new Error('This recording ID is already queued with different audio or metadata. Existing audio was not changed.'))
            tx.abort()
          }
          return // Matching duplicate from another tab; never overwrite stored bytes.
        }
        const current = drafts.get('current')
        current.onsuccess = () => {
          try {
            if (!current.result || current.result.recordingId !== item.id) {
              reject(new Error('This draft was already sent or replaced in another tab. Refresh to load the current recordings.'))
              tx.abort(); return
            }
            recordings.put({ ...item, audioSha256: digest })
            drafts.delete('current')
          } catch (err) { reject(err); tx.abort() }
        }
      }
      tx.oncomplete = () => resolve()
      tx.onerror = () => reject(tx.error)
      tx.onabort = () => reject(tx.error ?? new Error('Could not queue the recording.'))
    })
  } finally { db.close() }
}
