import { useCallback, useEffect, useReducer, useRef, useState } from 'react'
import { ApiError, type Job } from '../api'
import { ClinicalDraftView } from './ClinicalDraftView'
export { ClinicalDraftView } from './ClinicalDraftView'
import { approveClinical, getClinicalRevisions, getClinicalRun, getClinicalRuns, saveClinical,
  startClinical, type ClinicalGroup, type ClinicalHistory, type ClinicalItem, type ClinicalRun } from '../clinicalApi'
import { clinicalEditor, clinicalPermissions, initialClinicalEditor, prepareClinicalContent,
  type ClinicalEditor } from '../clinicalReviewState'

type Props = { job: Job; configured: boolean; online: boolean; disabled: boolean; transcriptDirty: boolean; transcriptStale: boolean;
  onStateChange?: (state: { dirty: boolean; busy: boolean }) => void }

export function ClinicalPanel(props: Props) {
  const [state, dispatch] = useReducer(clinicalEditor, initialClinicalEditor)
  const [runs, setRuns] = useState<ClinicalRun[]>([])
  const [history, setHistory] = useState<ClinicalHistory | null>(null)
  const [chosenRun, setChosenRun] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const sequence = useRef(0)
  const operation = useRef(false)
  const mounted = useRef(true)
  const selection = useRef('')
  const { job, online, onStateChange } = props

  useEffect(() => { mounted.current = true; return () => { mounted.current = false; sequence.current++ } }, [])
  useEffect(() => { onStateChange?.({ dirty: state.dirty, busy }) }, [state.dirty, busy, onStateChange])
  useEffect(() => () => onStateChange?.({ dirty: false, busy: false }), [onStateChange])

  const accept = useCallback(async (run: ClinicalRun, ticket: number, force: boolean) => {
    if (!mounted.current || ticket !== sequence.current) return
    dispatch({ type: 'remote', run, force })
    const [list, versions] = await Promise.all([getClinicalRuns(job.id), run.run_id && run.status === 'completed'
      ? getClinicalRevisions(job.id, run.run_id) : Promise.resolve(null)])
    if (!mounted.current || ticket !== sequence.current) return
    setRuns(list.runs); setHistory(versions)
  }, [job.id])

  const load = useCallback(async (force = false, showLoading = false) => {
    const ticket = ++sequence.current
    if (showLoading) setLoading(true)
    try {
      const run = await getClinicalRun(job.id, chosenRun || undefined)
      await accept(run, ticket, force)
      if (mounted.current && ticket === sequence.current) setError('')
    } catch (err) {
      if (mounted.current && ticket === sequence.current) setError((err as Error).message)
    } finally { if (mounted.current && ticket === sequence.current) setLoading(false) }
  }, [job.id, chosenRun, accept])

  useEffect(() => {
    if (!online) { setLoading(false); return }
    const key = `${job.id}:${chosenRun}`
    const force = selection.current !== key
    selection.current = key
    if (!operation.current) void load(force, true)
    const timer = window.setInterval(() => { if (!operation.current) void load() }, 4000)
    return () => { clearInterval(timer); sequence.current++ }
  }, [load, online, job.id, chosenRun, job.review_version])

  async function mutate(action: () => Promise<ClinicalRun>, message: string, toLatest = false) {
    if (operation.current) return
    operation.current = true; setBusy(true); setError(''); setNotice('')
    const ticket = ++sequence.current
    try {
      const run = await action()
      await accept(run, ticket, true)
      if (mounted.current && ticket === sequence.current) { setNotice(message); if (toLatest) setChosenRun('') }
    } catch (err) {
      if (mounted.current && ticket === sequence.current) {
        setError((err as Error).message)
        if (err instanceof ApiError && err.status === 409) dispatch({ type: 'conflict' })
      }
    } finally { operation.current = false; if (mounted.current) { setBusy(false); setLoading(false) } }
  }

  const blocked = props.disabled || busy || loading || !online
  const permissions = clinicalPermissions(state, job, blocked, props.transcriptDirty, props.transcriptStale)
  const run = state.remote
  const source = run?.input_snapshot
  const loadedSourceMatches = !!source && source.revision === job.current_revision
  const readOnly = permissions.readOnly || !loadedSourceMatches

  function changeItem(group: ClinicalGroup, index: number, item: ClinicalItem | null) {
    if (!state.content || readOnly) return
    const content = structuredClone(state.content)
    if (item) content[group][index] = item
    else content[group].splice(index, 1)
    dispatch({ type: 'edit', content }); setNotice('')
  }
  function save() {
    if (!permissions.canSave || !state.content || !source || !run?.run_id || !state.baseVersion || !job.review_version) return
    try {
      const content = prepareClinicalContent(state.content, source.english_text)
      void mutate(() => saveClinical(job.id, run.run_id!, state.baseVersion!, job.review_version!, content), 'Clinical draft saved.')
    } catch (err) { setError((err as Error).message) }
  }
  function reload() {
    if (state.dirty && !window.confirm('Replace unsaved clinical edits with the saved clinical draft?')) return
    void load(true, true); setNotice('')
  }
  function switchRun(id: string) {
    if (state.dirty && !window.confirm('Discard unsaved clinical edits and open the selected extraction?')) return
    setChosenRun(id); setHistory(null); setNotice('')
  }
  function switchRevision(value: string) {
    if (state.dirty && !window.confirm('Discard unsaved clinical edits and open the saved clinical revision?')) return
    if (value === 'current' && run) dispatch({ type: 'remote', run, force: true })
    else {
      const selected = history?.revisions.find(item => item.revision === Number(value))
      if (selected) dispatch({ type: 'history', revision: selected.revision, content: selected.draft.content })
    }
    setNotice('')
  }

  return <ClinicalDraftView {...props} state={state} runs={runs} history={history} chosenRun={chosenRun} busy={busy}
    loading={loading} error={error} notice={notice} readOnly={readOnly} permissions={permissions}
    onGenerate={() => { if (permissions.canGenerate && job.review_version && job.current_revision) {
      void mutate(() => startClinical(job.id, job.review_version!, job.current_revision!), 'Clinical extraction requested.', true)
    } }}
    onRetry={() => { if (permissions.canGenerate && run?.run_id && job.review_version && job.current_revision)
      void mutate(() => startClinical(job.id, job.review_version!, job.current_revision!, run.run_id), 'Clinical extraction retry requested.') }}
    onSave={save} onApprove={() => { if (permissions.canApprove && run?.run_id && state.baseVersion && state.loadedRevision && job.review_version)
      void mutate(() => approveClinical(job.id, run.run_id!, state.baseVersion!, job.review_version!, state.loadedRevision!), 'Clinical draft approved.') }}
    onReload={reload} onRun={switchRun} onRevision={switchRevision} onItem={changeItem} />
}

export type ViewProps = Props & { state: ClinicalEditor; runs: ClinicalRun[]; history: ClinicalHistory | null; chosenRun: string;
  busy: boolean; loading: boolean; error: string; notice: string; readOnly: boolean;
  permissions: ReturnType<typeof clinicalPermissions>; onGenerate: () => void; onRetry: () => void; onSave: () => void;
  onApprove: () => void; onReload: () => void; onRun: (id: string) => void; onRevision: (value: string) => void;
  onItem: (group: ClinicalGroup, index: number, item: ClinicalItem | null) => void }
