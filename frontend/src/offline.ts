export type PendingRecording = {
  id: string
  name: string
  language: string
  createdAt: string
  audio: Blob
}

const DB_NAME = 'pulsepak-pending-v1'
const STORE = 'recordings'
const DRAFTS = 'capture-drafts'
export type CaptureDraft = {
  id: 'current'; audio: Blob; name: string; language: string;
  durationSec: number | null; source: 'recorded' | 'uploaded'; consent: boolean
}

function database(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 2)
    request.onupgradeneeded = () => {
      if (!request.result.objectStoreNames.contains(STORE)) request.result.createObjectStore(STORE, { keyPath: 'id' })
      if (!request.result.objectStoreNames.contains(DRAFTS)) request.result.createObjectStore(DRAFTS, { keyPath: 'id' })
    }
    request.onsuccess = () => {
      request.result.onversionchange = () => request.result.close()
      resolve(request.result)
    }
    request.onblocked = () => reject(new Error('Close older PulsePak tabs so local recordings can be opened.'))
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
export const getCaptureDraft = () => transact<CaptureDraft | undefined>('readonly', store => store.get('current'), DRAFTS)
export const saveCaptureDraft = (draft: CaptureDraft) => transact('readwrite', store => store.put(draft), DRAFTS)
export const removeCaptureDraft = () => transact('readwrite', store => store.delete('current'), DRAFTS)
export async function queueCaptureDraft(item: PendingRecording) {
  const db = await database()
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction([STORE, DRAFTS], 'readwrite')
      tx.objectStore(STORE).put(item)
      tx.objectStore(DRAFTS).delete('current')
      tx.oncomplete = () => resolve()
      tx.onerror = () => reject(tx.error)
      tx.onabort = () => reject(tx.error ?? new Error('Could not queue the recording.'))
    })
  } finally { db.close() }
}
