export type PendingRecording = {
  id: string
  name: string
  language: string
  createdAt: string
  audio: Blob
}

const DB_NAME = 'pulsepak-pending-v1'
const STORE = 'recordings'

function database(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1)
    request.onupgradeneeded = () => request.result.createObjectStore(STORE, { keyPath: 'id' })
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

async function transact<T>(mode: IDBTransactionMode, action: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await database()
  try {
    return await new Promise<T>((resolve, reject) => {
      const tx = db.transaction(STORE, mode)
      const request = action(tx.objectStore(STORE))
      let result: T
      request.onsuccess = () => { result = request.result }
      request.onerror = () => reject(request.error)
      tx.onerror = () => reject(tx.error)
      tx.oncomplete = () => resolve(result)
    })
  } finally {
    db.close()
  }
}

export const savePending = (item: PendingRecording) => transact('readwrite', store => store.put(item))
export const listPending = () => transact<PendingRecording[]>('readonly', store => store.getAll())
export const removePending = (id: string) => transact('readwrite', store => store.delete(id))
