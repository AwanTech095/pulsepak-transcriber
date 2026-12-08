import { useState } from 'react'
import { approveAndPublishSyntheticFhir, approveClinicalFhir, clinicalGroups, downloadClinicalExport, previewClinicalFhir, publishClinicalFhir,
  type ClinicalGroup, type ClinicalItem, type FhirPreviewItem } from '../clinicalApi'
import type { ViewProps } from './ClinicalPanel'
import { Icon } from './Icon'

const titles: Record<ClinicalGroup, string> = {
  patient_information: 'Patient information', presenting_complaints: 'Presenting complaints', symptom_details: 'Symptom details',
  medical_history: 'Medical history', surgical_procedure_history: 'Procedures & surgery', medications: 'Medications',
  allergies: 'Allergies', measurements: 'Measurements', examination_findings: 'Examination findings',
  stated_assessments: 'Stated assessments', investigations: 'Investigations', instructions_follow_up: 'Instructions & follow-up',
}
const label = (key: string) => key.replace(/_/g, ' ').replace(/^./, value => value.toUpperCase())
const eventLabels: Record<string, string> = { draft_created: 'Draft generated', revision_saved: 'Draft saved', approved: 'Approved',
  approval_invalidated: 'Approval cleared after editing', input_approval_invalidated: 'Approval cleared after transcript change' }

export function ClinicalDraftView(p: ViewProps) {
  const [selected, setSelected] = useState<ClinicalGroup | null>(null)
  const [downloading, setDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState('')
  const run = p.state.remote
  const content = p.state.content
  const failed = run?.status === 'failed' || run?.status === 'cancelled'
  const configurationChanged = run?.configuration_current === false
  const historical = p.state.historicalRevision !== null || run?.is_latest === false
  const revision = p.state.historicalRevision ?? p.state.loadedRevision
  const active = selected ?? clinicalGroups.find(group => content?.[group].length) ?? clinicalGroups[0]
  const hadApproval = p.history?.events.some(event => event.event === 'approved' && event.revision === revision)
  const total = content ? clinicalGroups.reduce((count, group) => count + content[group].length, 0) : 0
  const downloadDisabled = p.busy || p.loading || !p.online || downloading || !run?.run_id || p.permissions.active
  const automatic = !!run?.fhir_automatic
  async function download(kind: 'json' | 'zip') {
    if (downloadDisabled || !run?.run_id) return
    setDownloading(true); setDownloadError('')
    try {
      const file = await downloadClinicalExport(p.job.id, run.run_id, kind)
      const url = URL.createObjectURL(file.blob)
      const anchor = document.createElement('a')
      anchor.href = url; anchor.download = file.filename
      document.body.appendChild(anchor); anchor.click(); anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) { setDownloadError((error as Error).message) }
    finally { setDownloading(false) }
  }
  return <section className="clinical-panel clinical-composed" aria-label="Clinical draft">
    <header className="clinical-document-header"><div><span className="clinical-eyebrow">{revision ? `Clinical revision ${revision}` : 'Consultation record'}</span>
      <h2>Consultation summary</h2></div><span className={`state ${run?.stale || p.state.dirty || historical ? 'paused' : run?.approved_revision ? 'ok' : 'idle'}`}>
        {run?.stale ? 'Outdated transcript' : historical ? `Historical revision ${revision}` : p.state.dirty ? 'Unsaved changes' : run?.approved_revision ? `Approved revision ${run.approved_revision}` : 'Awaiting review'}</span></header>
    {p.error && <div className="banner bad" role="alert">{p.error}</div>}
    {downloadError && <div className="banner bad" role="alert">{downloadError}</div>}
    {p.notice && <p className="clinical-notice" role="status">{p.notice}</p>}
    {!p.online && <p className="banner warning">Reconnect to save the clinical draft. Unsaved edits are retained in this page.</p>}
    {!p.permissions.inputReady && <p className="banner warning">Save and approve the current transcripts before generating or approving a clinical draft.</p>}
    {run?.stale && <p className="banner warning">The transcript has changed. Generate a new draft from the current approved transcript.</p>}
    {p.state.conflict && <p className="banner warning" role="alert">A newer clinical review is saved or the input has changed. Your edits are retained. Compare before reloading.</p>}
    <div className="clinical-tools">
      {(!content || run?.stale || run?.is_latest === false) && <button className="btn p" disabled={!p.permissions.canGenerate || !p.configured || (!!failed && !run?.stale && !configurationChanged)} onClick={p.onGenerate}>Generate clinical draft</button>}
      {failed && !run?.stale && !configurationChanged && <button className="btn s" disabled={!p.permissions.canGenerate || !p.configured} onClick={p.onRetry}>Retry extraction</button>}
      {content && <span className="clinical-item-total">{total} recorded {total === 1 ? 'detail' : 'details'}</span>}
      <button className="btn s" disabled={downloadDisabled || run?.status !== 'completed'}
        title={run?.status === 'completed' ? 'Download the initial generated clinical revision' : 'Available after a clinical draft is generated'}
        onClick={() => void download('json')}>Download initial JSON</button>
      <button className="btn s" disabled={downloadDisabled}
        title={run?.run_id ? 'Download the selected extraction run and its metadata' : 'Available after an extraction run'}
        onClick={() => void download('zip')}>Download experiment files</button>
      <div className="sp" /><button className="link" disabled={p.busy || !p.online} onClick={p.onReload}><Icon name="rotate" size={14} />Reload</button>
    </div>
    {(p.loading || p.permissions.active) && <p className="mut small" role="status">{p.permissions.active ? 'Preparing clinical draft…' : 'Loading clinical draft…'}</p>}
    {failed && run?.error && <p className="banner bad">{run.error}</p>}
    {content ? <div className="clinical-layout"><nav className="clinical-section-nav" aria-label="Clinical sections"><span className="clinical-nav-title">Sections</span>
      {clinicalGroups.map((group, index) => <button key={group} className={active === group ? 'on' : ''} aria-pressed={active === group} aria-controls="clinical-section-body"
        onClick={() => setSelected(group)}><span className="clinical-section-number">{String(index + 1).padStart(2, '0')}</span><span>{titles[group]}</span>
        <span className="clinical-section-count">{content[group].length || '—'}</span></button>)}
      </nav><div className="clinical-section-body" id="clinical-section-body"><div className="clinical-section-title"><div><span className="clinical-eyebrow">Section {clinicalGroups.indexOf(active) + 1}</span>
        <h3>{titles[active]}</h3></div><span className="count">{content[active].length}</span></div>
        {historical && <p className="mut small">Historical draft · read only</p>}
        {content[active].length ? content[active].map((item, index) => <ClinicalItemRow key={`${active}-${index}`} group={active} item={item} index={index}
          disabled={p.readOnly} onChange={next => p.onItem(active, index, next)} onRemove={() => p.onItem(active, index, null)} />)
          : <div className="clinical-section-empty"><Icon name="file" size={27} /><p>No information recorded</p></div>}
      </div></div> : !p.loading && !p.permissions.active && !failed && <div className="clinical-start-empty"><Icon name="file" size={34} /><h3>No clinical draft yet</h3></div>}
    {!!p.runs.length && <details className="clinical-version-drawer"><summary>Version history<span>{p.history?.revisions.length ?? 0} saved {p.history?.revisions.length === 1 ? 'version' : 'versions'}</span></summary>
      <div className="clinical-history-controls"><label>Extraction<select aria-label="Clinical extraction history" value={p.chosenRun} disabled={p.busy || !p.online} onChange={e => p.onRun(e.target.value)}>
        <option value="">Latest extraction</option>{p.runs.map(item => <option key={item.run_id} value={item.run_id}>Transcript {item.input_revision} · {item.status}{item.stale ? ' · outdated' : ''}{item.created_at ? ` · ${new Date(item.created_at).toLocaleString()}` : ''}</option>)}</select></label>
        {!!p.history?.revisions.length && <label>Clinical revision<select aria-label="Clinical draft revision" value={p.state.historicalRevision ?? 'current'} disabled={p.busy} onChange={e => p.onRevision(e.target.value)}>
          <option value="current">Current saved revision {run?.draft_revision}</option>{p.history.revisions.map(item => <option value={item.revision} key={item.revision}>{item.revision} · {item.origin === 'model' ? 'Generated' : 'Reviewed'} (read only)</option>)}</select></label>}
      </div><ol className="clinical-events">{p.history?.events.map(event => <li key={event.id}>{eventLabels[event.event] ?? label(event.event)} · revision {event.revision} · {new Date(event.created_at).toLocaleString()}</li>)}</ol></details>}
    {content && <footer className="clinical-actionbar"><div><b>{p.state.dirty ? 'Unsaved clinical changes' : `Saved revision ${revision}`}</b><span>
      {historical ? hadApproval ? 'Approval recorded in history' : 'No approval recorded for this revision' : run?.approved_revision ? `Clinical approval: revision ${run.approved_revision}` : 'Awaiting clinical approval'}</span></div>
      <div className="review-actions"><button className="btn s" disabled={!p.permissions.canSave} onClick={p.onSave}>Save clinical draft</button>
        {!automatic && <button className="btn p" disabled={!p.permissions.canApprove} onClick={p.onApprove}>Approve clinical revision</button>}</div></footer>}
    {revision != null && content && run?.run_id && automatic && !historical &&
      !p.state.dirty && !p.readOnly && p.state.baseVersion && p.job.review_version &&
      <FhirPublication key={`automatic:${run.run_id}:${revision}`} disabled={p.busy || !p.online}
        publication={run.fhir_publication} automatic
        publish={() => approveAndPublishSyntheticFhir(p.job.id, run.run_id!, p.state.baseVersion!, p.job.review_version!, revision)} />}
    {revision != null && content && run?.run_id && !historical &&
      !p.state.dirty && !p.readOnly && p.state.baseVersion && p.job.review_version &&
      !run.fhir_automatic && !run.fhir_publication && <FhirPreview key={`preview:${run.run_id}:${p.state.baseVersion}:${p.job.review_version}`} disabled={p.busy || !p.online}
        content={content} validate={(patient, encounter) => previewClinicalFhir(p.job.id, run.run_id!, p.state.baseVersion!,
          p.job.review_version!, revision, patient, encounter)}
        approve={async (patient, encounter) => {
          await approveClinicalFhir(p.job.id, run.run_id!, p.state.baseVersion!, p.job.review_version!, revision, patient, encounter)
          p.onReload()
        }} />}
    {revision != null && revision === run?.approved_revision && run.run_id && run.fhir_publication && !historical && !automatic &&
      !p.state.dirty && !p.readOnly && p.state.baseVersion && p.job.review_version &&
      <FhirPublication key={`${run.run_id}:${p.state.baseVersion}`} disabled={p.busy || !p.online}
        publication={run.fhir_publication}
        publish={() => publishClinicalFhir(p.job.id, run.run_id!, p.state.baseVersion!, p.job.review_version!, revision)} />}
  </section>
}

function FhirPreview({ disabled, content, validate, approve }: {
  disabled: boolean
  content: NonNullable<ViewProps['state']['content']>
  validate: (patient: string, encounter: string) => Promise<{ items: FhirPreviewItem[] }>
  approve: (patient: string, encounter: string) => Promise<void>
}) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [items, setItems] = useState<FhirPreviewItem[] | null>(null)
  const [opened, setOpened] = useState(false)
  const [target, setTarget] = useState<{ patient: string; encounter: string } | null>(null)
  const ready = !!items?.some(item => item.resource) && !items?.some(item =>
    item.severity === 'error' || item.validation?.some(issue => ['error', 'fatal'].includes(issue.severity)))
  return <details className="clinical-version-drawer" onToggle={event => { if (event.currentTarget.open) setOpened(true) }}>
    <summary>Review FHIR mapping</summary>
    {opened && <form className="clinical-history-controls" onChange={() => { setItems(null); setError('') }}
      onSubmit={async event => {
        event.preventDefault()
        if (disabled || pending) return
        const fields = new FormData(event.currentTarget)
        setPending(true)
        setItems(null)
        setError('')
        try {
          const patient = String(fields.get('patient')).trim()
          const encounter = String(fields.get('encounter')).trim()
          const result = await validate(patient, encounter)
          setTarget({ patient, encounter })
          setItems(result.items)
        } catch (err) { setError((err as Error).message) }
        finally { setPending(false) }
      }}>
      <label>FHIR patient ID<input name="patient" required maxLength={64} disabled={disabled || pending} /></label>
      <label>FHIR encounter ID<input name="encounter" required maxLength={64} disabled={disabled || pending} /></label>
      <button className="btn s" disabled={disabled || pending}>{pending ? 'Validating…' : 'Validate draft'}</button>
    </form>}
    {error && <p role="alert">{error}</p>}
    {items && <div aria-live="polite">
      <p>{items.filter(item => item.resource).length} mapped resources</p>
      {items.map(item => <details key={`${item.section}:${item.index}`}>
        <summary>{titles[item.section]} {item.index + 1} · {item.resource?.resourceType ?? 'No resource'}{
          item.severity === 'error' || item.validation?.some(issue => ['error', 'fatal'].includes(issue.severity)) ? ' · Validation error' : ''}</summary>
        {item.issue && <p>{item.issue}</p>}
        {item.validation?.map((issue, index) => <p key={index}>{label(issue.severity)} · {issue.detail}</p>)}
        {content[item.section][item.index]?.evidence.map(span => <blockquote key={`${span.start}:${span.end}`}>{span.quote}</blockquote>)}
        {item.resource && <pre>{JSON.stringify(item.resource, null, 2)}</pre>}
      </details>)}
      <button className="btn p" disabled={disabled || pending || !ready || !target} onClick={async () => {
        if (!target || !ready) return
        setPending(true)
        setError('')
        try { await approve(target.patient, target.encounter) }
        catch (err) { setError((err as Error).message) }
        finally { setPending(false) }
      }}>Approve synthetic FHIR draft</button>
    </div>}
  </details>
}

function FhirPublication({ disabled, publication, publish, automatic = false }: {
  disabled: boolean
  publication?: NonNullable<ViewProps['state']['remote']>['fhir_publication']
  publish: () => Promise<{ resources: string[]; created: boolean }>
  automatic?: boolean
}) {
  const [pending, setPending] = useState(false)
  const [message, setMessage] = useState('')
  const [resources, setResources] = useState(publication?.resources ?? [])
  return <details className="clinical-version-drawer" open={automatic || undefined}><summary>Synthetic FHIR publication</summary>
    {publication && <p>Patient {publication.patient_id} · Encounter {publication.encounter_id}</p>}
    {resources.length > 0 && <ul>{resources.map(resource => <li key={resource}>{resource}</li>)}</ul>}
    <button className="btn s" disabled={disabled || pending} onClick={async () => {
      if (disabled || pending) return
      setPending(true)
      setMessage('')
      try {
        const result = await publish()
        setResources(result.resources)
        setMessage(result.created ? 'FHIR resources published.' : 'FHIR resources already published.')
      } catch (error) { setMessage((error as Error).message) }
      finally { setPending(false) }
    }}>{pending ? 'Validating and publishing…' : resources.length ? 'Confirm publication' :
      publication?.status === 'failed' ? 'Retry publication' : automatic ? 'Approve & publish synthetic draft' : 'Publish to HAPI'}</button>
    {message && <p role="status">{message}</p>}
  </details>
}

function itemSummary(group: ClinicalGroup, item: ClinicalItem) {
  if (group === 'medications') return { title: String(item.name || item.description), value: [item.dose, item.unit, item.route, item.frequency, item.duration].filter(Boolean).join(' · ') || 'Details not specified' }
  if (group === 'measurements') return { title: String(item.name), value: [item.value, item.unit].filter(Boolean).join(' ') }
  return { title: label(String(item.field)), value: String(item.value) }
}

function ClinicalItemRow({ item, group, index, disabled, onChange, onRemove }: {
  item: ClinicalItem; group: ClinicalGroup; index: number; disabled: boolean; onChange: (item: ClinicalItem) => void; onRemove: () => void
}) {
  const [editing, setEditing] = useState(false)
  const summary = itemSummary(group, item)
  const note = group === 'medications' ? item.use === 'explicit_plan' ? 'Discussed medication plan' : item.use === 'reported_history' ? 'Medication history' : 'Medication use uncertain'
    : group === 'measurements' ? item.source === 'chart_mentioned' ? 'Chart-mentioned value' : item.source === 'patient_report' ? 'Patient-reported value' : item.source === 'clinician_stated' ? 'Clinician-stated value' : 'Source uncertain' : null
  const fields = group === 'medications' ? ['name', 'description', 'dose', 'unit', 'route', 'frequency', 'duration', 'use']
    : group === 'measurements' ? ['name', 'value', 'unit', 'source'] : ['field', 'value']
  const options: Record<string, string[]> = { assertion: ['present', 'denied', 'uncertain', 'not_applicable'],
    use: ['reported_history', 'explicit_plan', 'uncertain'], source: ['patient_report', 'chart_mentioned', 'clinician_stated', 'uncertain'] }
  const update = (field: string, value: string) => onChange({ ...item, [field]: value || (['context', 'name', 'dose', 'unit', 'route', 'frequency', 'duration'].includes(field) ? null : '') })
  return <article className={`clinical-record-row ${editing ? 'editing' : ''}`} aria-label={`${titles[group]} item ${index + 1}`}>
    <div className="clinical-row-summary"><div><h4>{summary.title}</h4><p>{summary.value}</p></div>
      {item.assertion !== 'not_applicable' && <span className={`clinical-assertion ${item.assertion}`}>{label(item.assertion)}</span>}
      {!disabled && <button className="link clinical-edit" aria-expanded={editing} onClick={() => setEditing(!editing)}>{editing ? 'Done' : 'Edit'}</button>}</div>
    {!editing && (note || item.context) && <p className="clinical-row-context">{[note, item.context].filter(Boolean).join(' · ')}</p>}
    {editing && <fieldset disabled={disabled}><div className="clinical-fields">{[...fields, 'assertion'].map(field => <label key={field}>{field === 'field' ? 'Detail' : field === 'assertion' ? 'Status' : field === 'use' ? 'Medication use' : label(field)}
      {options[field] ? <select aria-label={`${titles[group]} ${index + 1} ${field}`} value={String(item[field] ?? '')} onChange={e => update(field, e.target.value)}>
        {options[field].map(value => <option key={value} value={value}>{label(value)}</option>)}</select>
        : <input aria-label={`${titles[group]} ${index + 1} ${field}`} value={String(item[field] ?? '')} placeholder="Not specified" onChange={e => update(field, e.target.value)} />}</label>)}</div>
      <details className="clinical-row-extra"><summary>Additional details</summary><label>Context<input value={String(item.context ?? '')} onChange={e => update('context', e.target.value)} /></label>
        <label>Missing details<input value={item.missing_details.join(', ')} onChange={e => onChange({ ...item, missing_details: e.target.value.split(',').map(value => value.trim()).filter(Boolean) })} /></label></details>
      <div className="clinical-row-edit-actions"><button className="link" disabled={disabled} onClick={() => setEditing(false)}>Done editing</button>
        <button className="link danger" disabled={disabled} onClick={onRemove}>Remove item</button></div>
    </fieldset>}
  </article>
}
