import { useEffect, useRef, useState, type RefObject } from 'react'
import { AppShell, type WorkspaceView } from './components/AppShell'
import { Icon } from './components/Icon'
import { DiarizationPanel } from './components/DiarizationPanel'
import { ClinicalPanel } from './components/ClinicalPanel'
import { useWorkspace, type Workspace } from './hooks/useWorkspace'
import type { Job } from './api'
import { useOfflineShell } from './hooks/useOfflineShell'

const labels: Record<string, string> = { awaiting_provider: 'Awaiting setup', queued: 'Queued', processing: 'Processing',
  needs_review: 'Awaiting review', approved: 'Approved', failed: 'Needs attention', cleanup_failed: 'Cleanup needed', deleting: 'Deleting' }
const stageLabels: Record<string, string> = { queued: 'Waiting to process', starting: 'Preparing recording',
  transcribing: 'Transcribing the conversation', translating: 'Preparing English translation', complete: 'Transcript ready' }
const languages = [{ value: 'auto', label: 'Auto' }, { value: 'ur', label: 'Urdu' }, { value: 'pa', label: 'Punjabi' }, { value: 'en', label: 'English' }]

function clock(seconds: number | null | undefined) {
  if (seconds == null || !Number.isFinite(seconds)) return '--:--'
  const total = Math.max(0, Math.floor(seconds))
  return `${Math.floor(total / 60).toString().padStart(2, '0')}:${(total % 60).toString().padStart(2, '0')}`
}
function Status({ job }: { job: Job }) {
  const color = job.status === 'approved' ? 'ok' : job.status === 'needs_review' ? 'paused' :
    ['failed', 'cleanup_failed'].includes(job.status) ? 'rec-on' : ['queued', 'processing'].includes(job.status) ? 'info' : 'idle'
  return <span className={`state ${color}`}>{job.status === 'approved' && <Icon name="checkCircle" size={14} />}{labels[job.status] ?? job.status}</span>
}

export default function App() {
  const w = useWorkspace()
  const offlineShell = useOfflineShell()
  const [view, setView] = useState<WorkspaceView>(window.location.hash === '#clinical' ? 'clinical' : window.location.hash === '#reviews' ? 'reviews' : 'consultations')
  const [search, setSearch] = useState('')
  const active = ['starting', 'recording', 'paused'].includes(w.rec.state)
  const reviewCount = w.jobs.filter(job => job.status === 'needs_review').length
  const recordings = w.jobs.filter(job => job.filename.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()))

  function navigate(next: WorkspaceView) {
    if (w.busy || active) return
    if (next !== view && w.dirty) { w.setMessage('Save or reload your transcript edits before leaving this review.'); return }
    if (next !== view && w.clinicalDirty && !window.confirm('Discard unsaved clinical draft edits and leave this review?')) return
    setView(next); window.history.replaceState(null, '', `#${next}`)
  }
  function select(job: Job) { if (w.selectJob(job.id)) navigate('reviews') }
  const refresh = () => w.refresh().catch(() => w.setMessage('Could not reach the backend. Device recordings remain saved; check that the backend is running.'))

  return <AppShell view={view} onNavigate={navigate} reviewCount={reviewCount} connected={w.connected} offline={!w.online}
    search={search} setSearch={setSearch} refresh={refresh} disabled={w.busy || active}>
    <div className="hd"><div><h1>{view === 'consultations' ? 'Consultation' : view === 'clinical' ? 'Clinical draft' : 'Transcript review'}</h1></div>
      <div className="sp" /><div className="pbar"><span className="sel"><Icon name={view === 'consultations' ? 'mic' : 'clipboard'} size={18} color="#64748B" />
        {view === 'consultations' ? 'Urdu · Punjabi · English' : view === 'clinical' ? 'Clinical review' : `${reviewCount} awaiting review`}</span></div></div>

    {w.message && <div className="banner notice" role="status"><Icon name="alert" size={18} /><span>{w.message}</span>
      <button className="dismiss" onClick={() => w.setMessage('')} aria-label="Dismiss message"><Icon name="x" size={17} /></button></div>}
    {!w.online && <div className="banner offline-banner"><Icon name="alert" size={18} />You are offline. Completed recordings can be saved on this device and sent when connected.</div>}
    {w.connected && !w.config?.configured && <div className="banner warning"><Icon name="alert" size={18} />The backend is connected, but its API key needs configuration before transcription can begin.</div>}
    {w.config?.test_mode && <div className="banner warning" role="status">Offline test preview: recordings are stored, but transcripts use fixed sample text. Real transcription is available through the normal backend.</div>}
    {w.config?.storage_warnings?.map(warning => <div className="banner warning" key={warning}><Icon name="alert" size={18} />{warning}</div>)}
    {w.storageError && <div className="banner warning" role="alert"><span>Device storage unavailable: {w.storageError}</span>
      <button className="link" onClick={() => w.restoreLocalDraft()}>Retry storage</button></div>}

    {view === 'clinical' ? <ClinicalPage w={w} openTranscript={() => navigate('reviews')} /> : <div className="ws">
      <div className="col">
        <RecordingDetails w={w} />
        <div className="card library"><div className="panel-heading"><h2>Saved recordings <span className="count">{w.jobs.length}</span></h2>
          <button className="link" onClick={refresh} disabled={w.busy}>Refresh</button></div>
          <div className="recording-list">
            {recordings.length === 0 ? <div className="empty compact"><Icon name="file" size={27} /><p>{search ? 'No recordings match your search.' : 'Your uploaded recordings will appear here.'}</p></div> : recordings.map(job =>
              <button className={`recording-row ${w.selectedId === job.id ? 'selected' : ''}`} key={job.id} disabled={w.busy || active} onClick={() => select(job)}>
                <div className="recording-icon"><Icon name="file" size={19} /></div><div className="recording-info"><b title={job.filename}>{job.filename}</b>
                  <small>{clock(job.audio_seconds)} · {job.created_at ? new Date(job.created_at).toLocaleDateString() : 'Saved recording'}</small><span className={`row-status status-${job.status}`}>{labels[job.status] ?? job.status}</span></div>
                <Icon name="arrowRight" size={16} color="#94A3B8" /></button>)}
          </div>
        </div>
        <div className="card pending-card"><div className="panel-heading"><h2>On this device <span className="count">{w.pending.length}</span></h2>
          <button className="link" disabled={!w.online || w.syncingNow || !w.pending.length} onClick={() => w.sync().catch(() => w.setMessage('Sync could not finish. Your device recordings are retained.'))}>{w.syncingNow ? 'Syncing…' : 'Sync now'}</button></div>
          {offlineShell !== 'development' && <p className="mut small" role="status">{offlineShell === 'ready' ? 'Offline ready' : offlineShell === 'preparing' ? 'Preparing offline access…' : 'Offline page setup unavailable — reconnect and reload.'}</p>}
          {!w.pending.length ? <p className="mut small">No recordings waiting to upload.</p> : w.pending.map(item => <div className="pending-item" key={item.id}><Icon name="upload" size={18} color="#92400E" />
            <div><b>{item.name}</b><small>{w.uploadingId === item.id ? 'Uploading' : 'Pending upload'} · {(item.audio.size / 1_000_000).toFixed(1)} MB</small>
              <QueuedAudio audio={item.audio} name={item.name} /></div></div>)}
        </div>
      </div>
      <div className="col">
        {view === 'consultations' ? <CapturePanel w={w} openReview={() => navigate('reviews')} /> : <ReviewPanel w={w} openClinical={() => navigate('clinical')} />}
      </div>
    </div>}
  </AppShell>
}

export function ClinicalPage({ w, openTranscript }: { w: Workspace; openTranscript: () => void }) {
  const job = w.selected
  return <div className="clinical-page"><div className="card clinical-casebar">
    <label><span>Recording</span><select aria-label="Clinical draft recording" value={w.selectedId ?? ''} disabled={w.busy}
      onChange={event => w.selectJob(event.target.value)}><option value="" disabled>Select a recording</option>
      {w.jobs.map(item => <option key={item.id} value={item.id} disabled={!['needs_review', 'approved'].includes(item.status)}>{item.filename}</option>)}</select></label>
    {job && <><span className="clinical-case-revision">Transcript {job.current_revision ? `revision ${job.current_revision}` : 'not ready'}</span>
      <button className="btn s" disabled={w.busy} onClick={openTranscript}>View transcript<Icon name="arrowRight" size={16} /></button></>}
  </div>
    {job && w.canReview && !w.deleting ? <div className="card clinical-document"><ClinicalPanel key={`clinical-${job.id}`} job={job}
      configured={!!w.config?.configured} online={w.online && w.connected} disabled={w.busy} transcriptDirty={w.dirty}
      transcriptStale={w.stale} onStateChange={w.setClinicalState} /></div>
      : <div className="card review-empty"><div className="empty-icon"><Icon name="file" size={32} /></div>
        <h2>{job ? 'Complete the transcript review first' : 'Select a recording to view its clinical draft'}</h2></div>}
  </div>
}

function RecordingDetails({ w }: { w: Workspace }) {
  const job = w.selected
  return <div className="card"><div className="pc"><div className="pch"><div className="av"><Icon name="mic" size={23} /></div>
    <div className="detail-heading"><b>{job ? 'Recording details' : 'Consultation workspace'}</b></div></div>
    {job ? <><p className="detail-filename">{job.filename}</p><Status job={job} /><div className="kv"><span>Duration</span><span>{clock(job.audio_seconds)}</span>
      <span>Language</span><span>{languages.find(item => item.value === job.language)?.label ?? 'Automatic'}</span>
      <span>Revision</span><span>{job.current_revision ? `Revision ${job.current_revision}` : 'Not ready yet'}</span>
      <span>Audio</span><span>{job.audio_available === false ? 'Unavailable' : 'Available'}</span></div></> :
      <p className="mut small">No recording selected.</p>}
  </div></div>
}

export function CapturePanel({ w, openReview }: { w: Workspace; openReview: () => void }) {
  const [over, setOver] = useState(false)
  const active = w.rec.state === 'recording' || w.rec.state === 'paused'
  const locked = active || w.rec.state === 'starting' || w.busy || !w.localReady
  const canCapture = w.consent && !locked && (!w.config?.synthetic_consultations || !!w.visit)
  const sent = w.submitted && w.jobs.find(job => job.id === w.submitted?.id)
  if (w.capture) return <div className="card"><div className="rec"><span className="state idle">{w.capture.source === 'recorded' ? 'Recording finished' : 'File selected'}</span>
    <CapturePreview audio={w.capture.audio} name={w.capture.name} duration={w.capture.durationSec} downloadFallback={!!w.draftSaveError} />
    <p className="mut small">{w.draftSaved ? 'Draft saved on this device.' : w.draftSaveError ? 'Draft not saved.' : 'Saving draft…'}</p>
    {w.draftSaveError && <div className="banner bad" role="alert">{w.draftSaveError}
      <button className="link" disabled={w.busy} onClick={w.retrySaveCapture}>Retry save</button></div>}
    <div className="row-btns"><button className="btn s" disabled={w.busy} onClick={w.discardCapture}><Icon name="rotate" size={18} />Discard and start again</button>
      <button className="btn p" disabled={w.busy || !w.draftSaved} onClick={w.sendCapture}>{w.busy ? 'Saving…' : w.online ? 'Send for transcription' : 'Queue for transcription'}<Icon name="arrowRight" size={18} /></button></div>
  </div></div>
  if (w.submitted && !active) return <div className="card"><div className="rec submitted">
    {sent ? <Status job={sent} /> : <span className="state paused">Saved on this device</span>}
    <div className="timer">{clock(sent ? sent.audio_seconds : w.submitted.durationSec)}</div>
    <div className="filebox"><Icon name="file" color="#1B609F" /><div><b>{w.submitted.name}</b><small>{sent ? stageLabels[sent.processing_stage ?? ''] ?? labels[sent.status] : 'Waiting for upload / sync'}</small></div></div>
    {sent && ['queued', 'processing'].includes(sent.status) && <div className="progress indeterminate" role="progressbar" aria-label={stageLabels[sent.processing_stage ?? ''] ?? 'Processing'}><i /></div>}
    {sent?.error && <div className="banner bad"><Icon name="alert" />{sent.error}</div>}
    <div className="row-btns"><button className="btn s" disabled={w.busy} onClick={() => w.setSubmitted(null)}><Icon name="mic" size={18} />New recording</button>
      {sent && <button className="btn p" onClick={openReview} disabled={w.busy}>Open in Reviews<Icon name="arrowRight" size={18} /></button>}</div>
  </div></div>
  return <div className="card"><div className="rec" style={{ paddingTop: 36 }}>
    {w.config?.synthetic_consultations && <PatientVisit w={w} />}
    <span className={`state ${w.rec.state === 'recording' ? 'rec-on' : w.rec.state === 'paused' ? 'paused' : 'idle'}`}>
      {w.rec.state === 'recording' && <span className="dot" />}{w.rec.state === 'recording' ? 'Recording' : w.rec.state === 'paused' ? 'Paused' : w.rec.state === 'starting' ? 'Opening microphone…' : 'Ready to record'}</span>
    <div className={`timer ${active ? '' : 'dim'}`}>{clock(w.rec.elapsed)}</div>
    {active && <div className="wave" aria-hidden="true">{w.rec.levels.map((level, index) => <i key={index} style={{ height: `${Math.round(8 + level * 48)}px`, opacity: w.rec.state === 'paused' ? .3 : .45 + index % 3 * .2 }} />)}</div>}
    <div className="ctrls">{!active ? <button className="cb" onClick={w.rec.start} disabled={!canCapture}>
      <span className="circ start"><Icon name="mic" size={36} color="#fff" /></span><span className="cb-l blue">Start recording</span></button> : <>
      <button className="cb" onClick={w.rec.state === 'recording' ? w.rec.pause : w.rec.resume}><span className="circ ghostc"><Icon name={w.rec.state === 'recording' ? 'pause' : 'play'} size={24} /></span>{w.rec.state === 'recording' ? 'Pause' : 'Resume'}</button>
      <button className="cb" onClick={w.rec.stop}><span className="circ stopc"><Icon name="stop" size={30} color="#fff" /></span><span className="cb-l red">Stop and finish</span></button></>}</div>
    {w.rec.error && <div className="banner bad"><Icon name="alert" />{w.rec.error}</div>}
    <div className="opts"><div><div className="lab">Language context</div><div className="chips">{languages.map(item => <button key={item.value}
      className={`chip ${w.language === item.value ? 'on' : ''}`} disabled={locked} aria-pressed={w.language === item.value} onClick={() => w.setLanguage(item.value)}>{item.label}</button>)}</div>
      </div>
      <div><div className="lab">Consent</div><label className="consent"><input type="checkbox" checked={w.consent} disabled={locked} onChange={event => w.setConsent(event.target.checked)} />
        <span className={`cbx ${w.consent ? 'on' : ''}`}>{w.consent && <Icon name="check" size={12} color="#fff" stroke={3.5} />}</span>Patient agreed to recording</label></div></div>
    {!active && <div className={`drop ${over ? 'over' : ''} ${canCapture ? '' : 'off'}`} onDragOver={event => { event.preventDefault(); if (canCapture) setOver(true) }}
      onDragLeave={() => setOver(false)} onDrop={event => { event.preventDefault(); setOver(false); if (canCapture) w.chooseFile(event.dataTransfer.files[0]) }}>
      <span className="circ up"><Icon name="upload" size={20} color="#1B609F" /></span><div><b>Or upload a recording</b><small>WAV, MP3, M4A, WEBM & more · up to 25 MB</small></div>
      <label className={`browse btn s ${canCapture ? '' : 'disabled'}`}><span>Browse</span><input aria-label="Choose an audio file" type="file" disabled={!canCapture}
        accept="audio/*,.mp4,.mpeg,.mpga,.flac" onChange={event => { w.chooseFile(event.target.files?.[0]); event.target.value = '' }} /></label></div>}
    {!w.consent && !active && <p className="mut small consent-hint">Confirm recording consent to enable the microphone or upload.</p>}
  </div></div>
}

function PatientVisit({ w }: { w: Workspace }) {
  const [kind, setKind] = useState<'new' | 'returning'>('returning')
  const [value, setValue] = useState('')
  const request = useRef<{ key: string; id: string } | null>(null)
  if (w.visit) return <div className="filebox"><div><b>{w.visit.patient_name}</b>
    <small>Registration ID {w.visit.registration_id} · Visit ready</small></div>
    <button className="link" disabled={w.busy || ['starting', 'recording', 'paused'].includes(w.rec.state)}
      onClick={w.changeConsultationPatient}>Change patient</button></div>
  return <form className="clinical-history-controls" onSubmit={event => {
    event.preventDefault()
    const input = value.trim()
    if (!input || w.busy || !w.connected) return
    const key = JSON.stringify([kind, input])
    if (request.current?.key !== key) request.current = { key, id: crypto.randomUUID() }
    void w.openConsultation(request.current.id, kind === 'new' ? { name: input } : { registration_id: input })
  }}>
    <label>Patient for this visit<select value={kind} disabled={w.busy}
      onChange={event => { setKind(event.target.value === 'new' ? 'new' : 'returning'); setValue('') }}>
      <option value="returning">Returning patient</option><option value="new">New patient</option>
    </select></label>
    <label>{kind === 'new' ? 'Synthetic patient name' : 'Patient registration ID'}
      <input value={value} required maxLength={kind === 'new' ? 120 : 67} disabled={w.busy}
        onChange={event => setValue(event.target.value)} /></label>
    <button className="btn p" disabled={w.busy || !w.connected || !value.trim()}>
      {kind === 'new' ? 'Register & start visit' : 'Find patient & start visit'}
    </button>
    {!w.connected && <p className="mut small">Connect to PulsePak to prepare a visit.</p>}
  </form>
}

function CapturePreview({ audio, name, duration, downloadFallback = false }: { audio: Blob; name: string; duration: number | null; downloadFallback?: boolean }) {
  const [url, setUrl] = useState<string>()
  const [seconds, setSeconds] = useState(duration)
  useEffect(() => {
    const next = URL.createObjectURL(audio)
    setUrl(next)
    return () => URL.revokeObjectURL(next)
  }, [audio])
  useEffect(() => { setSeconds(duration) }, [duration])
  return <><div className="timer">{clock(seconds)}</div><div className="filebox"><Icon name="file" size={20} color="#1B609F" /><div className="file-info"><b>{name}</b><small>{(audio.size / 1_000_000).toFixed(1)} MB</small></div>
    <audio controls src={url} aria-label="Preview selected audio" onLoadedMetadata={event => { if (Number.isFinite(event.currentTarget.duration)) setSeconds(event.currentTarget.duration) }} /></div>
    {downloadFallback && <a className="link" href={url} download={name}>Download audio copy</a>}</>
}

function QueuedAudio({ audio, name }: { audio: Blob; name: string }) {
  const [url, setUrl] = useState<string>()
  useEffect(() => {
    const next = URL.createObjectURL(audio); setUrl(next)
    return () => URL.revokeObjectURL(next)
  }, [audio])
  return <audio className="queued-player" controls preload="metadata" src={url} aria-label={`Preview queued recording ${name}`}
    onPlay={event => { const current = event.currentTarget; document.querySelectorAll('audio').forEach(player => { if (player !== current) player.pause() }) }} />
}

export function ReviewPanel({ w, openClinical }: { w: Workspace; openClinical?: () => void }) {
  const job = w.selected
  const first = useRef<HTMLTextAreaElement | null>(null)
  const [focus, setFocus] = useState<'both' | 'source' | 'english'>('both')
  if (!job) return <div className="card review-empty"><div className="empty-icon"><Icon name="clipboard" size={34} /></div><h2>Select a recording to review</h2></div>
  return <div className="card review-panel"><div className="review-heading"><div><h2>Conversation transcript</h2><p className="mut small">{job.filename}</p></div><Status job={job} /></div>
    {job.audio_available !== false && !w.deleting ? <ReviewAudio source={`/api/jobs/${job.id}/audio`} player={w.player} /> :
      <div className="banner warning"><Icon name="alert" size={18} />{w.deleting ? 'Deletion requested. Finish cleanup using the action below.' : 'Audio is unavailable. Saved transcripts and exports remain accessible.'}</div>}
    {(job.error || job.deletion?.error) && <div className="banner bad"><Icon name="alert" size={18} />{job.deletion?.error ?? job.error}</div>}
    {job.review_notice && <div className="banner warning"><Icon name="alert" size={18} />{job.review_notice}</div>}
    {['queued', 'processing'].includes(job.status) && <div className="processing-state"><span className="state info">{stageLabels[job.processing_stage ?? ''] ?? 'Preparing transcript'}</span>
      <div className="progress indeterminate" role="progressbar" aria-label="Transcript processing"><i /></div></div>}
    {['failed', 'awaiting_provider'].includes(job.status) && <div className="retry-row"><p className="mut small">{job.result?.original_text ? 'Source transcript saved.' : 'Recording saved.'}</p>
      <button className="btn s" disabled={w.busy || !w.config?.configured || job.audio_available === false} onClick={w.retry}><Icon name="rotate" size={17} />{job.status === 'failed' ? 'Retry processing' : 'Process recording'}</button></div>}
    {(w.canReview || !!job.result?.original_text) && !w.deleting && <>
      <div className="transcript-toolbar"><div className="tabs" aria-label="Transcript display">{(['both', 'source', 'english'] as const).map(item =>
        <button key={item} className={focus === item ? 'on' : ''} aria-pressed={focus === item} onClick={() => setFocus(item)}>{item === 'both' ? 'Both transcripts' : item === 'source' ? 'Original' : 'English'}</button>)}</div>
        <span className="mut small">{w.revision ? `Revision ${w.revision}` : 'Partial result'}</span></div>
      <div className={`transcript-grid ${focus !== 'both' ? 'single' : ''}`}>
        {focus !== 'english' && <label className="transcript-field"><span>Original transcript</span><textarea ref={first} dir="auto" aria-label="Original transcript"
          value={w.original} disabled={!w.canReview || w.busy} onChange={event => w.setOriginal(event.target.value)} placeholder="The original transcript will appear here." /></label>}
        {focus !== 'source' && <label className="transcript-field"><span>English translation</span><textarea dir="ltr" aria-label="English translation"
          value={w.english} disabled={!w.canReview || w.busy} onChange={event => w.setEnglish(event.target.value)} placeholder="The English translation will appear here." /></label>}
      </div>
    </>}
    {w.canReview && <><div className="review-context"><span className={w.dirty ? 'unsaved' : ''}>{w.dirty ? 'Unsaved changes' : `Saved revision ${w.revision}`}</span>
      <span>{job.approved_revision ? `Approved revision ${job.approved_revision}` : 'Awaiting approval'}</span></div>
      {w.stale && <div className="banner warning"><Icon name="alert" />A newer review is saved in another session. Your edits are retained; compare before reloading.</div>}
      <div className="review-actions"><button className="btn s" disabled={w.busy || w.stale || w.reviewVersion === null} onClick={() => w.save(false)}><Icon name="file" size={17} />Save draft</button>
        <button className="btn p" disabled={w.busy || w.dirty || w.stale || w.revision === null} onClick={() => w.save(true)}><Icon name="checkCircle" size={18} />Approve saved revision</button>
        <button className="link reload" onClick={w.reloadReview} disabled={w.busy}>Reload saved text</button></div>
      <button className="link clinical-shortcut" disabled={w.busy || w.dirty || w.stale} onClick={openClinical}>Open clinical draft<Icon name="arrowRight" size={15} /></button>
      <p className="mut small review-help">Save changes before approval or export.</p>
      <section className="export-section"><div><h3>Export transcript</h3></div>
        <div className="export-controls"><label className="revision-picker">Revision<select aria-label="Export saved revision" value={w.exportRevision ?? ''} disabled={w.busy} onChange={event => w.setExportRevision(Number(event.target.value))}>
          {(w.exportRevisions.length ? w.exportRevisions : w.revision ? [w.revision] : []).map(number => <option value={number} key={number}>{number}{number === w.revision ? ' (current)' : ' (earlier)'}</option>)}</select></label>
          <button className="btn s" disabled={w.busy || w.dirty || w.stale || w.exportRevision === null} onClick={() => w.download('txt')}>Download TXT</button>
          <button className="btn s" disabled={w.busy || w.dirty || w.stale || w.exportRevision === null} onClick={() => w.download('html')}>Formatted HTML</button></div></section>
    </>}
    {w.canReview && !w.deleting && <DiarizationPanel key={job.id} jobId={job.id} available={job.audio_available !== false} configured={!!w.config?.configured} disabled={w.busy} player={w.player} />}
    <div className="delete-section"><div><b>Recording storage</b><p className="mut small">Retained until you explicitly delete this recording.</p></div><button className="delete-button" onClick={w.removeRecording}
      disabled={w.busy || w.clinicalDirty || (!w.deleting && (w.dirty || w.stale)) || ['queued', 'processing', 'deleting'].includes(job.status)}>{job.status === 'cleanup_failed' ? 'Retry deletion' : 'Delete recording'}</button></div>
  </div>
}

function ReviewAudio({ source, player }: { source: string; player: RefObject<HTMLAudioElement | null> }) {
  useEffect(() => {
    const current = player.current
    if (!current) return
    current.pause()
    current.src = source
    current.load()
    return () => { current.pause(); current.removeAttribute('src'); current.load() }
  }, [source, player])
  return <audio ref={player} controls preload="metadata" className="player" src={source} aria-label="Play consultation recording"
    onPlay={() => { document.querySelectorAll('audio').forEach(other => { if (other !== player.current) other.pause() }) }} />
}
