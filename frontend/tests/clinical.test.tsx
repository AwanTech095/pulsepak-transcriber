import { test } from 'node:test'
import assert from 'node:assert/strict'
import { renderToStaticMarkup } from 'react-dom/server'
import fixture from '../../backend/tests/fixtures/clinical_extraction/history.json'
import { ClinicalDraftView } from '../src/components/ClinicalPanel'
import { clinicalEditor, clinicalPermissions, initialClinicalEditor, newClinicalItem, prepareClinicalContent } from '../src/clinicalReviewState'
import { approveClinical, saveClinical, downloadClinicalExport, type ClinicalContent, type ClinicalRun } from '../src/clinicalApi'
import { ApiError, type Job } from '../src/api'

const job = { id: 'synthetic-job', status: 'approved', current_revision: 2, approved_revision: 2, review_version: 4 } as Job
const run: ClinicalRun = { status: 'completed', run_id: 'synthetic-run', stale: false, is_latest: true,
  review_version: 1, draft_revision: 1, approved_revision: null, draft: fixture.expected_draft as ClinicalRun['draft'],
  input_snapshot: { revision: 2, original_text: 'Synthetic source.', english_text: fixture.source_text } }
const loaded = () => clinicalEditor(initialClinicalEditor, { type: 'remote', run })
const changed = () => {
  const content = structuredClone(run.draft!.content)
  content.patient_information[0].value = 'Age: 60 years'
  return clinicalEditor(loaded(), { type: 'edit', content })
}
const noAction = () => {}
function view(state = loaded(), overrides: Record<string, unknown> = {}) {
  const props = { job, configured: true, online: true, disabled: false, transcriptDirty: false, transcriptStale: false,
    state, runs: [run], history: { revisions: [{ revision: 1, created_at: '2026-11-09T00:00:00Z', origin: 'model', draft: run.draft! }], events: [] },
    chosenRun: '', busy: false, loading: false, error: '', notice: '', readOnly: clinicalPermissions(state, job, false, false, false).readOnly,
    permissions: clinicalPermissions(state, job, false, false, false),
    onGenerate: noAction, onRetry: noAction, onSave: noAction, onApprove: noAction, onReload: noAction,
    onRun: noAction, onRevision: noAction, onItem: noAction, onAdd: noAction, ...overrides }
  return renderToStaticMarkup(<ClinicalDraftView {...props} />)
}
function button(html: string, name: string) {
  const element = [...html.matchAll(/<button\b[^>]*>[\s\S]*?<\/button>/g)].find(match => match[0].replace(/<[^>]+>/g, '') === name)
  assert.ok(element, `Missing button ${name}`)
  return element[0]
}

test('polling cannot overwrite unsaved clinical edits after another session saves', () => {
  const edited = changed()
  const remote = { ...run, review_version: 2, draft_revision: 2 }
  const state = clinicalEditor(edited, { type: 'remote', run: remote })
  assert.equal(state.content!.patient_information[0].value, 'Age: 60 years')
  assert.equal(state.baseVersion, 1)
  assert.equal(state.dirty, true)
  assert.equal(state.conflict, true)
  assert.equal(clinicalPermissions(state, job, false, false, false).canSave, false)
})

test('dirty clinical editor is preserved if the latest extraction changes', () => {
  const state = clinicalEditor(changed(), { type: 'remote', run: { ...run, run_id: 'another-run' } })
  assert.equal(state.loadedRunId, run.run_id)
  assert.equal(state.conflict, true)
  assert.equal(state.content!.patient_information[0].value, 'Age: 60 years')
})

test('explicit reload and successful save clear local conflict and unsaved flags', () => {
  const remote = { ...run, review_version: 3, draft_revision: 2 }
  const state = clinicalEditor(changed(), { type: 'remote', run: remote, force: true })
  assert.equal(state.dirty, false)
  assert.equal(state.conflict, false)
  assert.equal(state.baseVersion, 3)
})

test('historical clinical revision remains visible when current draft polls', () => {
  let state = clinicalEditor(loaded(), { type: 'history', revision: 1, content: run.draft!.content })
  state = clinicalEditor(state, { type: 'remote', run: { ...run, draft_revision: 2, review_version: 3 } })
  assert.equal(state.historicalRevision, 1)
  const permissions = clinicalPermissions(state, job, false, false, false)
  assert.equal(permissions.readOnly, true)
  assert.equal(permissions.canApprove, false)
})

test('unsaved clinical changes allow save but disable approval', () => {
  const state = changed()
  const permissions = clinicalPermissions(state, job, false, false, false)
  assert.equal(permissions.canSave, true)
  assert.equal(permissions.canApprove, false)
  const html = view(state)
  assert.doesNotMatch(button(html, 'Save clinical draft'), /disabled=/)
  assert.match(button(html, 'Approve clinical revision'), /disabled=""/)
  assert.match(html, /Unsaved clinical changes/)
})

test('stale input, offline state, unsaved transcript and old run block clinical approval', () => {
  const states = [{ ...run, stale: true }, { ...run, is_latest: false },
    { ...run, input_snapshot: { ...run.input_snapshot!, revision: 1 } }]
  for (const remote of states) assert.equal(clinicalPermissions(clinicalEditor(initialClinicalEditor, { type: 'remote', run: remote }), job, false, false, false).canApprove, false)
  for (const conditions of [[true, false, false], [false, true, false], [false, false, true]])
    assert.equal(clinicalPermissions(loaded(), job, ...conditions as [boolean, boolean, boolean]).canApprove, false)
})

test('compact clinical view shows one section and keeps evidence out of the interface', () => {
  const html = view()
  assert.match(html, /aria-label="Clinical draft"/)
  assert.match(html, /aria-label="Clinical draft revision"/)
  assert.match(html, /aria-label="Clinical sections"/)
  assert.match(html, /60 years/)
  assert.doesNotMatch(html, /Evidence from approved English transcript|I do not have diabetes|Original transcript|Add evidence quote/)
  assert.equal((html.match(/class="clinical-section-body"/g) ?? []).length, 1)
  assert.doesNotMatch(html, /<input|<textarea/)
  assert.doesNotMatch(button(html, 'Approve clinical revision'), /disabled=/)
  assert.doesNotMatch(html, /gpt-4|API model|experimental/i)
})

test('editing a compact item retains its hidden evidence in the save payload', () => {
  const state = changed()
  const content = prepareClinicalContent(state.content!, fixture.source_text)
  assert.deepEqual(content.patient_information[0].evidence, run.draft!.content.patient_information[0].evidence)
  assert.equal(content.patient_information[0].value, 'Age: 60 years')
})

test('approved clinical revision is identified and cannot be redundantly approved', () => {
  const state = clinicalEditor(initialClinicalEditor, { type: 'remote', run: { ...run, approved_revision: 1, review_version: 2 } })
  const html = view(state)
  assert.match(html, /Approved revision 1/)
  assert.match(button(html, 'Approve clinical revision'), /disabled=""/)
})

test('viewing an earlier clinical version never labels it as the current approved version', () => {
  const current = clinicalEditor(initialClinicalEditor, { type: 'remote', run: { ...run, draft_revision: 2, approved_revision: 2, review_version: 3 } })
  const historical = clinicalEditor(current, { type: 'history', revision: 1, content: run.draft!.content })
  const html = view(historical)
  assert.match(html, /Historical revision 1/)
  assert.doesNotMatch(html, /Approved revision 2|Clinical approval: revision 2/)
  assert.match(button(html, 'Approve clinical revision'), /disabled=""/)
})

test('failed extraction presents explicit retry instead of a second untargeted generate', () => {
  const state = clinicalEditor(initialClinicalEditor, { type: 'remote', run: { ...run, status: 'failed', draft: null } })
  const html = view(state)
  assert.match(button(html, 'Generate clinical draft'), /disabled=""/)
  assert.doesNotMatch(button(html, 'Retry extraction'), /disabled=/)
})

test('failed extraction using old configuration allows an explicit fresh generation', () => {
  const state = clinicalEditor(initialClinicalEditor, { type: 'remote', run: { ...run, status: 'failed', draft: null, configuration_current: false } })
  const html = view(state)
  assert.doesNotMatch(button(html, 'Generate clinical draft'), /disabled=/)
  assert.doesNotMatch(html, />Retry extraction</)
})

test('saving a located repeated quote preserves the selected occurrence', () => {
  const content = structuredClone(run.draft!.content)
  const source = fixture.source_text + '\n' + fixture.source_text
  const quote = content.medical_history[0].evidence[0].quote
  const start = source.lastIndexOf(quote)
  content.medical_history[0].evidence = [{ quote, start: [...source.slice(0, start)].length, end: [...source.slice(0, start + quote.length)].length }]
  const prepared = prepareClinicalContent(content, source)
  assert.deepEqual(prepared.medical_history[0].evidence, content.medical_history[0].evidence)
})

test('quote preparation calculates Unicode code-point offsets without normalizing source', () => {
  const content = structuredClone(run.draft!.content)
  const source = '\u{1F642}\r\n' + fixture.source_text
  const prepared = prepareClinicalContent(content, source)
  assert.equal(prepared.patient_information[0].evidence[0].start, content.patient_information[0].evidence[0].start + 3)
  assert.equal(content.patient_information[0].evidence[0].start, run.draft!.content.patient_information[0].evidence[0].start)
})

test('missing or repeated quotes cannot be submitted as grounded clinical facts', () => {
  const content = structuredClone(run.draft!.content)
  content.medical_history[0].evidence[0].quote = 'Not in source'
  assert.throws(() => prepareClinicalContent(content, fixture.source_text), /does not match/)
  const quote = run.draft!.content.medical_history[0].evidence[0].quote
  const unlocated = structuredClone(run.draft!.content)
  unlocated.medical_history[0].evidence[0].start = -1
  assert.throws(() => prepareClinicalContent(unlocated, fixture.source_text + quote), /more than once/)
})

test('new medicine details stay null and receive missing flags; empty facts need correction', () => {
  const content = structuredClone(run.draft!.content)
  content.medications[0].missing_details = []
  const prepared = prepareClinicalContent(content, fixture.source_text)
  assert.equal(prepared.medications[0].dose, null)
  assert.ok(prepared.medications[0].missing_details.includes('dose'))
  content.allergies.push(newClinicalItem('allergies'))
  assert.throws(() => prepareClinicalContent(content, fixture.source_text), /required fields/)
})

test('clinical API sends exact independent review versions and handles validation errors', async () => {
  const originalFetch = globalThis.fetch
  const calls: { path: string; method?: string; body: Record<string, unknown> }[] = []
  globalThis.fetch = async (input, init) => {
    calls.push({ path: String(input), method: init?.method, body: JSON.parse(String(init?.body)) })
    return new Response(JSON.stringify(run), { status: 200 })
  }
  try {
    await saveClinical(job.id, run.run_id!, 3, 4, run.draft!.content)
    await approveClinical(job.id, run.run_id!, 4, 4, 2)
    assert.equal(calls[0].method, 'PUT')
    assert.match(calls[0].path, /clinical-extraction\/runs\/synthetic-run\/review$/)
    assert.equal(calls[0].body.base_version, 3)
    assert.equal(calls[1].body.revision, 2)
    assert.equal(calls[1].body.transcript_base_version, 4)
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: [{ loc: ['body', 'content', 'allergies'], msg: 'Field required' }] }), { status: 422 })
    await assert.rejects(() => approveClinical(job.id, run.run_id!, 4, 4, 2), (error: unknown) => error instanceof ApiError && error.message.includes('content.allergies: Field required'))
  } finally { globalThis.fetch = originalFetch }
})

test('clinical export controls target initial JSON and experiment evidence even during unsaved review', () => {
  const html = view(changed())
  assert.doesNotMatch(button(html, 'Download initial JSON'), /disabled=/)
  assert.doesNotMatch(button(html, 'Download experiment files'), /disabled=/)
  assert.match(button(view(loaded(), { online: false }), 'Download initial JSON'), /disabled=""/)
  const failed = clinicalEditor(initialClinicalEditor, { type: 'remote', run: { ...run, status: 'failed', draft: null } })
  const failedHtml = view(failed)
  assert.match(button(failedHtml, 'Download initial JSON'), /disabled=""/)
  assert.doesNotMatch(button(failedHtml, 'Download experiment files'), /disabled=/)
  const notStarted = clinicalEditor(initialClinicalEditor, { type: 'remote', run: { status: 'not_started', draft: null } })
  assert.match(button(view(notStarted), 'Download initial JSON'), /disabled=""/)
  assert.match(button(view(notStarted), 'Download experiment files'), /disabled=""/)
})

test('clinical downloads request exact run artifacts and surface server errors', async () => {
  const originalFetch = globalThis.fetch
  const paths: string[] = []
  globalThis.fetch = async input => {
    paths.push(String(input))
    return new Response('artifact bytes', { status: 200, headers: { 'Content-Disposition': 'attachment; filename="initial-run.json"' } })
  }
  try {
    const result = await downloadClinicalExport(job.id, run.run_id!, 'json')
    assert.equal(result.filename, 'initial-run.json')
    assert.equal(await result.blob.text(), 'artifact bytes')
    await downloadClinicalExport(job.id, run.run_id!, 'zip')
    assert.match(paths[0], /synthetic-run\/export.json$/)
    assert.match(paths[1], /synthetic-run\/experiment.zip$/)
    globalThis.fetch = async () => new Response(JSON.stringify({ detail: 'No initial draft for failed run.' }), { status: 409 })
    await assert.rejects(() => downloadClinicalExport(job.id, run.run_id!, 'json'), /No initial draft/)
  } finally { globalThis.fetch = originalFetch }
})
