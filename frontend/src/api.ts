export type Job = {
  id: string
  filename: string
  status: string
  audio_seconds: number
  language: string | null
  error: string | null
  result: {
    original_text: string
    english_text: string
    model: string
    segments: unknown[]
    speaker_turns?: { speaker_id: string; text: string }[]
    speaker_roles?: { speaker_id: string; role: 'doctor' | 'patient' | 'other' | 'unknown'; evidence: string }[]
  } | null
  corrected_original: string | null
  corrected_english: string | null
}

async function response<T>(request: Promise<Response>): Promise<T> {
  const res = await request
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail || `Request failed (${res.status})`)
  }
  return res.json() as Promise<T>
}

export const getConfig = () => response<{ configured: boolean; model: string; max_bytes: number }>(fetch('/api/config'))
export const getJobs = () => response<Job[]>(fetch('/api/jobs'))
export const uploadRecording = (id: string, audio: Blob, name: string, language: string) =>
  response<Job>(fetch(`/api/recordings/${id}?filename=${encodeURIComponent(name)}&language=${encodeURIComponent(language)}`, {
    method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: audio,
  }))
export const startProcessing = (id: string) => response<Job>(fetch(`/api/jobs/${id}/process`, { method: 'POST' }))
export const saveReview = (id: string, original_text: string, english_text: string, approved: boolean) =>
  response<Job>(fetch(`/api/jobs/${id}/review`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ original_text, english_text, approved }) }))
