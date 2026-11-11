import type { Job } from './api'
import { clinicalGroups, type ClinicalContent, type ClinicalGroup, type ClinicalItem, type ClinicalRun } from './clinicalApi'

export type ClinicalEditor = {
  remote: ClinicalRun | null; content: ClinicalContent | null; saved: string
  baseVersion: number | null; loadedRunId: string | null; loadedRevision: number | null
  historicalRevision: number | null; dirty: boolean; conflict: boolean
}
export const initialClinicalEditor: ClinicalEditor = { remote: null, content: null, saved: '', baseVersion: null,
  loadedRunId: null, loadedRevision: null, historicalRevision: null, dirty: false, conflict: false }
type Action = { type: 'remote'; run: ClinicalRun; force?: boolean } | { type: 'edit'; content: ClinicalContent }
  | { type: 'history'; revision: number; content: ClinicalContent } | { type: 'conflict' }
export function clinicalEditor(state: ClinicalEditor, action: Action): ClinicalEditor {
  if (action.type === 'conflict') return { ...state, conflict: true }
  if (action.type === 'edit') return { ...state, content: action.content, dirty: JSON.stringify(action.content) !== state.saved }
  if (action.type === 'history') return { ...state, content: structuredClone(action.content),
    historicalRevision: action.revision, dirty: false, conflict: false }
  const run = action.run
  if (!action.force && state.dirty) return { ...state, remote: run, conflict: state.conflict
    || state.loadedRunId !== run.run_id || state.baseVersion !== run.review_version }
  if (!action.force && state.historicalRevision !== null && state.loadedRunId === run.run_id) return { ...state, remote: run }
  return { remote: run, content: run.draft ? structuredClone(run.draft.content) : null,
    saved: run.draft ? JSON.stringify(run.draft.content) : '', baseVersion: run.review_version ?? null,
    loadedRunId: run.run_id ?? null, loadedRevision: run.draft_revision ?? null,
    historicalRevision: null, dirty: false, conflict: false }
}

export function clinicalPermissions(state: ClinicalEditor, job: Job, blocked: boolean, transcriptDirty: boolean, transcriptStale: boolean) {
  const run = state.remote
  const inputReady = job.status === 'approved' && job.current_revision === job.approved_revision && !transcriptDirty && !transcriptStale
  const active = run?.status === 'queued' || run?.status === 'processing'
  const readOnly = blocked || !inputReady || !!run?.stale || run?.is_latest === false || state.conflict
    || state.historicalRevision !== null || run?.status !== 'completed' || run?.input_snapshot?.revision !== job.current_revision
  return { readOnly, active, inputReady, canGenerate: !blocked && inputReady && !state.dirty && !active,
    canSave: !readOnly && state.dirty && state.baseVersion !== null,
    canApprove: !readOnly && !state.dirty && state.baseVersion !== null && state.loadedRevision !== null
      && run?.approved_revision !== state.loadedRevision }
}

export function newClinicalItem(group: ClinicalGroup): ClinicalItem {
  const common = { assertion: 'present' as const, context: null, evidence: [{ quote: '', start: 0, end: 0 }], missing_details: [] }
  if (group === 'medications') return { ...common, name: null, description: '', dose: null, unit: null,
    route: null, frequency: null, duration: null, use: 'reported_history',
    missing_details: ['name', 'dose', 'unit', 'route', 'frequency', 'duration'] }
  if (group === 'measurements') return { ...common, name: '', value: '', unit: null, source: 'uncertain', missing_details: ['unit'] }
  return { ...common, field: '', value: '' }
}

export function prepareClinicalContent(content: ClinicalContent, source: string): ClinicalContent {
  const next = structuredClone(content)
  for (const group of clinicalGroups) for (const item of next[group]) {
    for (const field of group === 'medications' ? ['description'] : group === 'measurements' ? ['name', 'value'] : ['field', 'value'])
      if (typeof item[field] !== 'string' || !(item[field] as string).trim()) throw new Error('Fill in each item’s required fields or remove the item.')
    const nullable = group === 'medications' ? ['name', 'dose', 'unit', 'route', 'frequency', 'duration'] : group === 'measurements' ? ['unit'] : []
    for (const field of nullable) {
      if (item[field] === '') item[field] = null
      item.missing_details = item.missing_details.filter(detail => detail !== field)
      if (item[field] === null) item.missing_details.push(field)
    }
    if (!item.evidence.length) throw new Error('Every clinical item needs an exact supporting quote.')
    item.evidence = item.evidence.map(span => {
      const characters = [...source]
      if (span.quote.trim() && Number.isInteger(span.start) && Number.isInteger(span.end)
        && span.start >= 0 && span.end > span.start && span.end <= characters.length
        && characters.slice(span.start, span.end).join('') === span.quote) return { ...span }
      const start = source.indexOf(span.quote)
      if (!span.quote.trim() || start < 0) throw new Error('An evidence quote does not match the saved English transcript exactly.')
      if (source.indexOf(span.quote, start + 1) !== -1) throw new Error('An evidence quote appears more than once. Include adjacent words to identify it.')
      return { quote: span.quote, start: [...source.slice(0, start)].length, end: [...source.slice(0, start + span.quote.length)].length }
    })
  }
  return next
}
