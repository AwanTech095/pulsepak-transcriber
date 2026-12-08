import { response } from './api'

export type Evidence = { quote: string; start: number; end: number }
export type ClinicalItem = {
  assertion: 'present' | 'denied' | 'uncertain' | 'not_applicable'
  context: string | null; evidence: Evidence[]; missing_details: string[]
  [field: string]: string | null | string[] | Evidence[]
}
export const clinicalGroups = ['patient_information', 'presenting_complaints', 'symptom_details', 'medical_history',
  'surgical_procedure_history', 'medications', 'allergies', 'measurements', 'examination_findings',
  'stated_assessments', 'investigations', 'instructions_follow_up'] as const
export type ClinicalGroup = typeof clinicalGroups[number]
export type ClinicalContent = Record<ClinicalGroup, ClinicalItem[]>
export type ClinicalDraft = { schema_version: string; status: 'draft'; content: ClinicalContent;
  provenance: { job_id: string; transcript_revision: number; input_kind: string; input_sha256: string; extractor: string; prompt_version: string } }
export type ClinicalRun = {
  status: 'not_started' | 'queued' | 'processing' | 'completed' | 'failed' | 'cancelled'
  run_id?: string; stale?: boolean; is_latest?: boolean; error?: string | null; created_at?: string
  configuration_current?: boolean
  input_revision?: number; draft_revision?: number | null; review_version?: number | null
  approved_revision?: number | null; approved_at?: string | null
  clinical_approval_status?: string; draft: ClinicalDraft | null
  fhir_publication?: { patient_id: string; encounter_id: string; status: 'ready' | 'failed' | 'succeeded'; resources: string[] }
  fhir_automatic?: boolean
  input_snapshot?: { revision: number; original_text: string; english_text: string }
}
export type ClinicalHistory = { revisions: { revision: number; created_at: string; origin: string; draft: ClinicalDraft }[];
  events: { id: number; event: string; revision: number; created_at: string }[] }
const url = (id: string) => `/api/jobs/${id}/clinical-extraction`
const runUrl = (id: string, run: string) => `${url(id)}/runs/${run}`
const post = (data: unknown) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) })
export const getClinicalRun = (id: string, run?: string) => response<ClinicalRun>(fetch(run ? runUrl(id, run) : url(id)))
export const getClinicalRuns = (id: string) => response<{ runs: ClinicalRun[] }>(fetch(`${url(id)}/runs`))
export const getClinicalRevisions = (id: string, run: string) => response<ClinicalHistory>(fetch(`${runUrl(id, run)}/revisions`))
export const startClinical = (id: string, base_version: number, revision: number, retry_run_id?: string) =>
  response<ClinicalRun>(fetch(url(id), post({ base_version, revision, ...(retry_run_id ? { retry_run_id } : {}) })))
export const saveClinical = (id: string, run: string, base_version: number, transcript_base_version: number, content: ClinicalContent) =>
  response<ClinicalRun>(fetch(`${runUrl(id, run)}/review`, { ...post({ base_version, transcript_base_version, content }), method: 'PUT' }))
export const approveClinical = (id: string, run: string, base_version: number, transcript_base_version: number, revision: number) =>
  response<ClinicalRun>(fetch(`${runUrl(id, run)}/approve`, post({ base_version, transcript_base_version, revision })))

export const approveClinicalFhir = (id: string, run: string, base_version: number,
  transcript_base_version: number, revision: number, patient_id: string, encounter_id: string) =>
  response<ClinicalRun>(fetch(`${runUrl(id, run)}/fhir/approve`,
    post({ base_version, transcript_base_version, revision, patient_id, encounter_id })))

export const publishClinicalFhir = (id: string, run: string, base_version: number,
  transcript_base_version: number, revision: number) =>
  response<{ resources: string[]; created: boolean }>(fetch(`${runUrl(id, run)}/fhir/publish`,
    post({ base_version, transcript_base_version, revision })))

export const approveAndPublishSyntheticFhir = (id: string, run: string, base_version: number,
  transcript_base_version: number, revision: number) =>
  response<{ resources: string[]; created: boolean }>(fetch(`${runUrl(id, run)}/fhir/automatic`,
    post({ base_version, transcript_base_version, revision })))

export type FhirPreviewItem = {
  section: ClinicalGroup
  index: number
  resource: { resourceType: string } | null
  issue: string | null
  severity: 'warning' | 'error' | null
  validation?: { severity: string; detail: string }[]
}

export const previewClinicalFhir = (id: string, run: string, base_version: number,
  transcript_base_version: number, revision: number, patient_id: string, encounter_id: string) =>
  response<{ items: FhirPreviewItem[] }>(fetch(`${runUrl(id, run)}/fhir/preview`,
    post({ base_version, transcript_base_version, revision, patient_id, encounter_id })))

export async function downloadClinicalExport(id: string, run: string, kind: 'json' | 'zip') {
  const res = await fetch(`${runUrl(id, run)}/${kind === 'json' ? 'export.json' : 'experiment.zip'}`)
  if (!res.ok) await response<never>(Promise.resolve(res))
  return { blob: await res.blob(), filename: res.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1]
    ?? `clinical-${id}-${run}.${kind}` }
}
