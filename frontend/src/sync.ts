import { ApiError } from './api'
import type { PendingRecording } from './offline'

export type SyncEvent = { kind: 'uploading' | 'received' | 'deleted' | 'failed'; item: PendingRecording; message?: string }

// No new IDs, processing retries or timers here: retries submit the stored bytes
// under the same ID. Local audio is removed only after a verifiable receipt/410.
export async function flushPending(deps: {
  online: () => boolean;
  list: () => Promise<PendingRecording[]>;
  upload: (item: PendingRecording) => Promise<{ id: string; status: string }>;
  remove: (id: string) => Promise<unknown>;
  event: (event: SyncEvent) => void;
}) {
  for (const item of await deps.list()) {
    if (!deps.online()) break
    deps.event({ kind: 'uploading', item })
    try {
      const receipt = await deps.upload(item)
      if (receipt.id !== item.id || !receipt.status) throw new Error('Upload receipt could not be verified. Retry using the saved recording.')
      await deps.remove(item.id)
      deps.event({ kind: 'received', item })
    } catch (err) {
      if (err instanceof ApiError && err.status === 410) {
        await deps.remove(item.id)
        deps.event({ kind: 'deleted', item }); continue
      }
      deps.event({ kind: 'failed', item, message: (err as Error).message })
      break
    }
  }
}
