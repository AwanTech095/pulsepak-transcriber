import { useCallback, useEffect, useRef, useState } from 'react'
import { approveReview, deleteRecording, downloadReview, getConfig, getJob, getJobs,
  getRevisions, prepareConsultation, saveReview, startProcessing, uploadRecording,
  type BackendConfig, type ConsultationVisit, type Job } from '../api'
import { getCaptureDraft, listPending, queueCaptureDraft, removeCaptureDraft, removePending,
  saveCaptureDraft, type CaptureDraft, type PendingRecording } from '../offline'
import { useRecorder } from './useRecorder'
import { flushPending } from '../sync'

export function useWorkspace() {
  const [online, setOnline] = useState(navigator.onLine)
  const [connected, setConnected] = useState(false)
  const [config, setConfig] = useState<BackendConfig | null>(null)
  const [pending, setPending] = useState<PendingRecording[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [language, setLanguage] = useState('auto')
  const [consent, setConsent] = useState(false)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [clinicalState, setClinicalState] = useState({ dirty: false, busy: false })
  const [syncingNow, setSyncingNow] = useState(false)
  const [localReady, setLocalReady] = useState(false)
  const [capture, setCapture] = useState<CaptureDraft | null>(null)
  const [visit, setVisit] = useState<ConsultationVisit | null>(null)
  const [draftSaved, setDraftSaved] = useState(false)
  const [draftSaveError, setDraftSaveError] = useState('')
  const [storageError, setStorageError] = useState('')
  const [uploadingId, setUploadingId] = useState<string | null>(null)
  const [submitted, setSubmitted] = useState<{ id: string; name: string; durationSec: number | null } | null>(null)
  const [original, setOriginal] = useState('')
  const [english, setEnglish] = useState('')
  const [reviewVersion, setReviewVersion] = useState<number | null>(null)
  const [revision, setRevision] = useState<number | null>(null)
  const [savedText, setSavedText] = useState({ original: '', english: '' })
  const [exportRevision, setExportRevision] = useState<number | null>(null)
  const [exportRevisions, setExportRevisions] = useState<number[]>([])
  const syncing = useRef(false)
  const syncAgain = useRef(false)
  const sending = useRef(false)
  const loadedReview = useRef<string | null>(null)
  const handledRecording = useRef<unknown>(null)
  const deletedIds = useRef(new Set<string>())
  const backendReachable = useRef(false)
  const player = useRef<HTMLAudioElement | null>(null)
  const rec = useRecorder(config?.max_seconds, config?.max_bytes)

  const refresh = useCallback(async () => {
    setPending(await listPending())
    if (!navigator.onLine) return
    try {
      const [configuration, updated] = await Promise.all([getConfig(), getJobs()])
      backendReachable.current = true; setConnected(true); setConfig(configuration)
      setJobs(updated.filter(job => !deletedIds.current.has(job.id)))
    } catch (err) { backendReachable.current = false; setConnected(false); throw err }
  }, [])

  const sync = useCallback(async () => {
    if (!navigator.onLine) return
    if (syncing.current) { syncAgain.current = true; return }
    syncing.current = true; setSyncingNow(true)
    try {
      do {
      syncAgain.current = false
      await flushPending({ online: () => navigator.onLine, list: listPending, remove: removePending,
        upload: item => uploadRecording(item.id, item.audio, item.name, item.language),
        event: ({ kind, item, message }) => {
          setUploadingId(kind === 'uploading' ? item.id : null)
          if (kind === 'received') setMessage(`${item.name} received by the server.`)
          if (kind === 'failed') setMessage(`${item.name} is saved on this device. ${message}`)
        } })
      await refresh()
      } while (syncAgain.current && navigator.onLine)
    } finally { syncing.current = false; setSyncingNow(false); setUploadingId(null) }
  }, [refresh])

  const restoreLocalDraft = useCallback(async (isCurrent: () => boolean = () => true) => {
    try {
      const draft = await getCaptureDraft()
      if (!isCurrent()) return
      if (draft) { setCapture(draft); setLanguage(draft.language); setConsent(draft.consent); setDraftSaved(true) }
      setStorageError(''); setLocalReady(true)
    } catch (err) {
      if (isCurrent()) { setStorageError((err as Error).message); setLocalReady(false) }
    }
  }, [])

  useEffect(() => {
    let active = true
    restoreLocalDraft(() => active)
    refresh().catch(() => undefined)
    if (navigator.onLine) sync().catch(() => undefined)
    const connected = () => { setOnline(true); sync().catch(() => undefined) }
    const disconnected = () => { setOnline(false); setConnected(false); backendReachable.current = false }
    window.addEventListener('online', connected)
    window.addEventListener('offline', disconnected)
    const timer = window.setInterval(() => {
      if (!navigator.onLine) return
      const wasReachable = backendReachable.current
      refresh().then(() => {
        if (!wasReachable && backendReachable.current) return sync()
      }).catch(() => undefined)
    }, 4000)
    return () => {
      active = false; clearInterval(timer)
      window.removeEventListener('online', connected); window.removeEventListener('offline', disconnected)
    }
  }, [refresh, sync, restoreLocalDraft])

  useEffect(() => {
    const selected = jobs.find(job => job.id === selectedId)
    const key = selected ? `${selected.id}:${selected.current_revision ? 'reviewable' : selected.result ? 'partial' : 'pending'}` : null
    if (selected && key !== loadedReview.current) {
      const text = { original: selected.corrected_original ?? selected.result?.original_text ?? '',
        english: selected.corrected_english ?? selected.result?.english_text ?? '' }
      setOriginal(text.original); setEnglish(text.english); setSavedText(text)
      setReviewVersion(selected.review_version ?? null); setRevision(selected.current_revision ?? null)
      loadedReview.current = key
    }
  }, [selectedId, jobs])

  async function rememberCapture(draft: CaptureDraft) {
    const identified = { ...draft, recordingId: draft.recordingId ?? visit?.recording_id ?? crypto.randomUUID() }
    setCapture(identified); setSubmitted(null); setDraftSaved(false); setDraftSaveError('')
    try { await saveCaptureDraft(identified); setDraftSaved(true) }
    catch (err) { setDraftSaveError(`Draft could not be saved. Keep this page open. ${(err as Error).message}`) }
  }

  useEffect(() => {
    if (rec.state !== 'stopped' || !rec.recording || handledRecording.current === rec.recording) return
    handledRecording.current = rec.recording
    const recording = rec.recording
    const extension = recording.mimeType.includes('mp4') ? 'm4a' : recording.mimeType.includes('ogg') ? 'ogg' : 'webm'
    rememberCapture({ id: 'current', audio: recording.blob, name: `consultation-${new Date().toISOString().replace(/[:.]/g, '-')}.${extension}`,
      language, consent, durationSec: recording.durationSec, source: 'recorded' })
    // Snapshot language/consent when the recording finishes, once per recording.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rec.state, rec.recording])

  async function openConsultation(id: string, patient: { name: string } | { registration_id: string }) {
    setBusy(true)
    try {
      setVisit(await prepareConsultation(id, patient))
      setConsent(false)
      setMessage('')
    } catch (err) { setMessage((err as Error).message) }
    finally { setBusy(false) }
  }

  async function chooseFile(file: File | undefined) {
    if (!file || !consent || !localReady || (config?.synthetic_consultations && !visit)) return
    if (!/\.(wav|mp3|mp4|mpeg|mpga|m4a|webm|ogg|flac)$/i.test(file.name)) { setMessage('Choose a supported audio file: WAV, MP3, MP4, M4A, WEBM, OGG or FLAC.'); return }
    if (!file.size || file.size > (config?.max_bytes ?? 25_000_000)) { setMessage('Choose a nonempty recording up to 25 MB.'); return }
    rec.reset()
    await rememberCapture({ id: 'current', audio: file, name: file.name, language, consent, durationSec: null, source: 'uploaded' })
  }

  async function sendCapture() {
    if (!capture || !capture.recordingId || !draftSaved || !capture.consent || sending.current) return
    if (capture.audio.size > (config?.max_bytes ?? 25_000_000)) { setMessage('Recording exceeds 25 MB. Keep a shorter recording.'); return }
    sending.current = true; setBusy(true)
    try {
      const item: PendingRecording = { id: capture.recordingId, audio: capture.audio, name: capture.name,
        language: capture.language, createdAt: new Date().toISOString() }
      await queueCaptureDraft(item)
      setSubmitted({ id: item.id, name: item.name, durationSec: capture.durationSec }); setSelectedId(item.id)
      setCapture(null); setVisit(null); setDraftSaved(false); setDraftSaveError(''); setConsent(false); rec.reset()
      setPending(await listPending())
      setMessage('Recording saved on this device and queued for transcription.')
      if (navigator.onLine) await sync().catch(() => undefined)
    } catch (err) { setMessage(`Could not queue the recording. ${(err as Error).message}`) }
    finally { sending.current = false; setBusy(false) }
  }

  async function discardCapture() {
    if (capture && !window.confirm('Discard this unsent recording draft from this device?')) return
    try { await removeCaptureDraft(); setCapture(null); setVisit(null); setDraftSaved(false); setDraftSaveError(''); setConsent(false); rec.reset() }
    catch (err) { setMessage((err as Error).message) }
  }

  const selected = jobs.find(job => job.id === selectedId)
  const canReview = selected?.status === 'needs_review' || selected?.status === 'approved'
  const dirty = original !== savedText.original || english !== savedText.english
  const stale = !!canReview && selected?.review_version !== reviewVersion
  const deleting = selected?.status === 'deleting' || selected?.status === 'cleanup_failed'

  useEffect(() => {
    if (!dirty && !clinicalState.dirty && !['starting', 'recording', 'paused'].includes(rec.state) && (!capture || draftSaved)) return
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = '' }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty, clinicalState.dirty, rec.state, capture, draftSaved])

  function selectJob(id: string | null) {
    if (clinicalState.busy) return false
    if (id !== selectedId && (dirty || clinicalState.dirty) && !window.confirm('Discard unsaved transcript or clinical draft edits and switch recordings? Saved revisions will remain.')) return false
    if (id !== selectedId) loadedReview.current = null
    setSelectedId(id)
    return true
  }

  async function reloadReview() {
    if (!selected) return
    if (dirty && !window.confirm('Replace your local edits with the latest saved text?')) return
    setBusy(true)
    try {
      const updated = await getJob(selected.id)
      setJobs(items => items.map(item => item.id === updated.id ? updated : item))
      const text = { original: updated.corrected_original ?? '', english: updated.corrected_english ?? '' }
      setOriginal(text.original); setEnglish(text.english); setSavedText(text)
      setReviewVersion(updated.review_version ?? null); setRevision(updated.current_revision ?? null)
      setMessage('Latest saved revision loaded.')
    } catch (err) { setMessage((err as Error).message) }
    finally { setBusy(false) }
  }

  async function save(approved: boolean) {
    if (!selected || stale || reviewVersion === null || revision === null || (approved && dirty)) return
    setBusy(true)
    try {
      const updated = approved ? await approveReview(selected.id, revision, reviewVersion) : await saveReview(selected.id, original, english, reviewVersion)
      setJobs(items => items.map(item => item.id === updated.id ? updated : item))
      setReviewVersion(updated.review_version ?? null); setRevision(updated.current_revision ?? null)
      setSavedText({ original: updated.corrected_original ?? '', english: updated.corrected_english ?? '' })
      setMessage(approved ? `Revision ${updated.current_revision} approved.` : updated.status === 'approved' ?
        'Text unchanged; the existing approval is retained.' : `Draft revision ${updated.current_revision} saved.`)
    } catch (err) { setMessage((err as Error).message) }
    finally { setBusy(false) }
  }

  useEffect(() => { setExportRevision(revision) }, [selectedId, revision])
  useEffect(() => {
    let active = true
    setExportRevisions([])
    if (selectedId && selected?.current_revision && !deleting) getRevisions(selectedId).then(history => {
      if (active) setExportRevisions(history.revisions.map(item => item.revision))
    }).catch(() => undefined)
    return () => { active = false }
  }, [selectedId, selected?.current_revision, deleting])

  async function download(format: 'txt' | 'html') {
    if (!selected || exportRevision === null || reviewVersion === null || dirty || stale) return
    setBusy(true)
    try {
      const file = await downloadReview(selected.id, exportRevision, reviewVersion, format)
      const url = URL.createObjectURL(file.blob)
      const anchor = document.createElement('a')
      anchor.href = url; anchor.download = file.filename; document.body.appendChild(anchor); anchor.click(); anchor.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
      setMessage(`Saved revision ${exportRevision} downloaded with its review status.`)
    } catch (err) { setMessage((err as Error).message) }
    finally { setBusy(false) }
  }

  async function removeRecording() {
    if (!selected || busy || clinicalState.busy || clinicalState.dirty || (!deleting && (dirty || stale))) return
    if (!window.confirm(`Delete "${selected.filename}" from this server, including audio, transcripts, revisions and model results? This cannot be undone. Downloaded copies are not removed.`)) return
    setBusy(true)
    try {
      player.current?.pause(); player.current?.removeAttribute('src'); player.current?.load()
      await deleteRecording(selected.id, reviewVersion)
      deletedIds.current.add(selected.id); setJobs(items => items.filter(item => item.id !== selected.id))
      setSelectedId(null); loadedReview.current = null
      setOriginal(''); setEnglish(''); setSavedText({ original: '', english: '' })
      setReviewVersion(null); setRevision(null); setExportRevision(null)
      if (submitted?.id === selected.id) setSubmitted(null)
      await removePending(selected.id).catch(() => undefined)
      setMessage('Recording and its server audio, transcripts and revision history deleted.')
    } catch (err) { setMessage((err as Error).message) }
    finally { setBusy(false); await refresh().catch(() => undefined) }
  }

  async function retry() {
    if (!selected || busy) return
    setBusy(true)
    try { await startProcessing(selected.id); await refresh() }
    catch (err) { setMessage((err as Error).message) }
    finally { setBusy(false) }
  }

  return { online, connected, config, pending, jobs, selected, selectedId, selectJob,
    language, setLanguage, consent, setConsent, message, setMessage, busy: busy || clinicalState.busy, syncingNow, localReady,
    clinicalDirty: clinicalState.dirty, setClinicalState,
    capture, draftSaved, draftSaveError, storageError, uploadingId, restoreLocalDraft,
    retrySaveCapture: () => capture ? rememberCapture(capture) : Promise.resolve(),
    submitted, setSubmitted, visit, openConsultation, rec, chooseFile, sendCapture, discardCapture,
    changeConsultationPatient: () => { setVisit(null); setConsent(false) },
    original, setOriginal, english, setEnglish, reviewVersion, revision, dirty, stale, deleting, canReview,
    exportRevision, setExportRevision, exportRevisions, player, refresh, sync, reloadReview, save, download, removeRecording, retry }
}

export type Workspace = ReturnType<typeof useWorkspace>
