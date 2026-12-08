export type ConsultationVisit = {
  recording_id: string; patient_id: string; encounter_id: string; registration_id: string; patient_name: string
}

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
  current_revision?: number
  review_version?: number
  approved_revision?: number | null
  approved_at?: string | null
  review_notice?: string
  created_at?: string
  processing_stage?: string
  attempts?: { number: number; status: string; stage: string; error: string | null }[]
  audio_available?: boolean
  consultation?: ConsultationVisit
  deletion?: { requested_at: string; attempts: number; error: string | null }
}

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message) }
}

export async function response<T>(request: Promise<Response>): Promise<T> {
  const res = await request
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    const detail = typeof data.detail === 'string' ? data.detail : Array.isArray(data.detail)
      ? data.detail.map((item: { loc?: (string | number)[]; msg?: string }) => `${item.loc?.slice(1).join('.') ?? 'Field'}: ${item.msg ?? 'Invalid value'}`).join('; ')
      : `Request failed (${res.status})`
    throw new ApiError(detail, res.status)
  }
  return res.json() as Promise<T>
}

export type BackendConfig = {
  test_mode?: boolean;
  synthetic_consultations?: boolean
  configured: boolean; model: string; translation_model?: string; max_bytes: number;
  max_seconds: number; storage_warnings?: string[]
}

export type SpeakerRun = {
  status: 'not_started' | 'queued' | 'processing' | 'completed' | 'failed'; model: string;
  run_id?: string; version?: number; attempt?: number; elapsed_seconds?: number; error?: string;
  speakers?: { id: string; label: string }[]; roles?: Record<string, string>;
  segments?: { id: string; speaker: string; start: number; end: number; text: string; overlap: boolean }[];
}
export const getSpeakerRun = (id: string) => response<SpeakerRun>(fetch(`/api/jobs/${id}/diarization`))
export const runDiarization = (id: string, retry = false) => response<SpeakerRun>(fetch(`/api/jobs/${id}/diarize`, {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ retry }),
}))
export const assignSpeakerRoles = (id: string, run_id: string, base_version: number, roles: Record<string, string>) =>
  response<SpeakerRun>(fetch(`/api/jobs/${id}/diarization/roles`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ run_id, base_version, roles }),
  }))
export const getConfig = () => response<BackendConfig>(fetch('/api/config'))
export const prepareConsultation = (id: string, patient: { name: string } | { registration_id: string }) =>
  response<ConsultationVisit>(fetch(`/api/consultations/${id}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(patient),
  }))
export const getJobs = () => response<Job[]>(fetch('/api/jobs'))
export const getJob = (id: string) => response<Job>(fetch(`/api/jobs/${id}`))
export const getRevisions = (id: string) => response<{ revisions: { revision: number }[] }>(fetch(`/api/jobs/${id}/revisions`))
export const uploadRecording = (id: string, audio: Blob, name: string, language: string) =>
  response<Job>(fetch(`/api/recordings/${id}?filename=${encodeURIComponent(name)}${language === 'auto' ? '' : `&language=${encodeURIComponent(language)}`}`, {
    method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: audio,
  }))
export const startProcessing = (id: string) => response<Job>(fetch(`/api/jobs/${id}/process`, { method: 'POST' }))
export const saveReview = (id: string, original_text: string, english_text: string, base_version: number) =>
  response<Job>(fetch(`/api/jobs/${id}/review`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ original_text, english_text, base_version }) }))
export const approveReview = (id: string, revision: number, base_version: number) =>
  response<Job>(fetch(`/api/jobs/${id}/approve`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ revision, base_version }) }))
export const deleteRecording = (id: string, base_version: number | null) =>
  response<{ id: string; deleted: boolean }>(fetch(`/api/jobs/${id}`, {
    method: 'DELETE', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ confirm: true, base_version }),
  }))

export async function downloadReview(id: string, revision: number, base_version: number, format: 'txt' | 'html') {
  const res = await fetch(`/api/jobs/${id}/export.${format}?revision=${revision}&base_version=${base_version}`)
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail || `Download failed (${res.status})`)
  }
  return { blob: await res.blob(), filename: res.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1]
    ?? `${id}-r${revision}.${format}` }
}
