import { useCallback, useEffect, useRef, useState } from 'react'
import { getConfig, getJobs, saveReview, startProcessing, uploadRecording, type Job } from './api'
import { listPending, removePending, savePending, type PendingRecording } from './offline'

const languages = [
  { value: 'ur', label: 'Urdu' },
  { value: 'pa', label: 'Pakistani Punjabi' },
  { value: 'en', label: 'English' },
]

export default function App() {
  const [online, setOnline] = useState(navigator.onLine)
  const [configured, setConfigured] = useState(false)
  const [pending, setPending] = useState<PendingRecording[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [language, setLanguage] = useState('ur')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [recording, setRecording] = useState(false)
  const [original, setOriginal] = useState('')
  const [english, setEnglish] = useState('')
  const recorder = useRef<MediaRecorder | null>(null)
  const syncing = useRef(false)
  const loadedReview = useRef<string | null>(null)

  const refresh = useCallback(async () => {
    setPending(await listPending())
    if (navigator.onLine) {
      const [config, updatedJobs] = await Promise.all([getConfig(), getJobs()])
      setConfigured(config.configured)
      setJobs(updatedJobs)
    }
  }, [])

  const sync = useCallback(async () => {
    if (syncing.current || !navigator.onLine) return
    syncing.current = true
    try {
      const items = await listPending()
      for (const item of items) {
        try {
          await uploadRecording(item.id, item.audio, item.name, item.language)
          await removePending(item.id)
          setMessage(`${item.name} reached the server. Processing may continue afterward.`)
        } catch (error) {
          setMessage(`${item.name} remains on this device: ${(error as Error).message}`)
          break
        }
      }
      await refresh()
    } finally {
      syncing.current = false
    }
  }, [refresh])

  useEffect(() => {
    refresh().catch(error => setMessage(`Local data could not be opened: ${error.message}`))
    if (navigator.onLine) sync().catch(error => setMessage(error.message))
    const connected = () => { setOnline(true); sync().catch(error => setMessage(error.message)) }
    const disconnected = () => setOnline(false)
    window.addEventListener('online', connected)
    window.addEventListener('offline', disconnected)
    const timer = window.setInterval(() => {
      if (navigator.onLine) getJobs().then(setJobs).catch(() => undefined)
    }, 5000)
    return () => {
      window.removeEventListener('online', connected)
      window.removeEventListener('offline', disconnected)
      window.clearInterval(timer)
    }
  }, [refresh, sync])

  useEffect(() => {
    const selected = jobs.find(job => job.id === selectedId)
    const key = selected ? `${selected.id}:${selected.result ? 'ready' : 'pending'}` : null
    if (selected && key !== loadedReview.current) {
      setOriginal(selected.corrected_original ?? selected.result?.original_text ?? '')
      setEnglish(selected.corrected_english ?? selected.result?.english_text ?? '')
      loadedReview.current = key
    }
  }, [selectedId, jobs])

  async function queueAudio(audio: Blob, name: string) {
    if (audio.size > 25_000_000) throw new Error('Recording exceeds the 25 MB prototype limit.')
    const item: PendingRecording = { id: crypto.randomUUID(), name, language,
      createdAt: new Date().toISOString(), audio }
    await savePending(item)
    setPending(await listPending())
    setMessage(`${name} is saved on this device and awaiting upload.`)
    if (navigator.onLine) await sync()
  }

  async function onFile(file: File | undefined) {
    if (!file) return
    try { await queueAudio(file, file.name) }
    catch (error) { setMessage((error as Error).message) }
  }

  async function startRecording() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const preferred = ['audio/webm;codecs=opus', 'audio/mp4']
        .find(type => MediaRecorder.isTypeSupported(type))
      const media = new MediaRecorder(stream, preferred ? { mimeType: preferred } : undefined)
      const chunks: BlobPart[] = []
      media.ondataavailable = event => { if (event.data.size) chunks.push(event.data) }
      media.onstop = () => {
        stream.getTracks().forEach(track => track.stop())
        const blob = new Blob(chunks, { type: media.mimeType })
        const extension = media.mimeType.includes('mp4') ? '.m4a' : media.mimeType.includes('ogg') ? '.ogg' : '.webm'
        queueAudio(blob, `recording-${new Date().toISOString().replace(/[:.]/g, '-')}${extension}`)
          .catch(error => setMessage(error.message))
      }
      recorder.current = media
      media.start(1000)
      setRecording(true)
      setMessage('Recording on this device. Stop to save it.')
    } catch (error) {
      setMessage(`Microphone unavailable: ${(error as Error).message}`)
    }
  }

  function stopRecording() {
    recorder.current?.stop()
    recorder.current = null
    setRecording(false)
  }

  const selected = jobs.find(job => job.id === selectedId)
  const canReview = selected?.status === 'needs_review' || selected?.status === 'approved'

  async function save(approved: boolean) {
    if (!selected) return
    setBusy(true)
    try {
      const updated = await saveReview(selected.id, original, english, approved)
      setJobs(items => items.map(item => item.id === updated.id ? updated : item))
      setMessage(approved ? 'Review approved and saved.' : 'Corrections saved as a draft.')
    } catch (error) { setMessage((error as Error).message) }
    finally { setBusy(false) }
  }

  return <div className="app-shell">
    <header className="topbar">
      <div className="brand"><span className="brand-mark">✦</span><div><strong>PulsePak</strong><small>Doctor workspace</small></div></div>
      <span className={`connection ${online ? 'connected' : 'disconnected'}`}>{online ? 'Online' : 'Offline'}</span>
    </header>
    <main>
      <section className="intro">
        <div><span className="eyebrow">Consultation transcription</span><h1>Record, review, and approve.</h1>
          <p>Capture a consultation here or upload an audio file. Recordings made without internet stay on this device until they reach the server.</p></div>
        <div className="model-badge"><span>Processing model</span><strong>Gemini 3.8 Flash</strong><small>{configured ? '3.7 and 3.5 Flash available as fallbacks' : 'Awaiting backend API key'}</small></div>
      </section>

      {message && <div className="notice" role="status">{message}<button onClick={() => setMessage('')} aria-label="Dismiss">×</button></div>}

      <div className="grid">
        <section className="card capture">
          <div className="section-heading"><div><span className="eyebrow">01 · Capture</span><h2>New recording</h2></div></div>
          <label className="field">Spoken language
            <select value={language} onChange={event => setLanguage(event.target.value)}>
              {languages.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
          </label>
          <label className="upload-zone"> <span className="upload-icon">↑</span><strong>Choose an audio file</strong><small>WAV, MP3, M4A, WEBM and other supported audio · up to 25 MB</small>
            <input type="file" accept="audio/*,.mpeg,.mpga" onChange={event => { onFile(event.target.files?.[0]); event.target.value = '' }} />
          </label>
          <div className="record-actions"><span>Or use your microphone</span>
            {recording ? <button className="danger" onClick={stopRecording}>■ Stop & save</button> :
              <button className="primary" onClick={startRecording}>● Start recording</button>}
          </div>
          <div className="pending-block"><div className="subheading"><h3>Pending on this device</h3><button onClick={() => sync().catch(error => setMessage(error.message))} disabled={!online || pending.length === 0}>Sync now</button></div>
            {pending.length === 0 ? <p className="muted">No recordings waiting to upload.</p> : pending.map(item =>
              <div className="pending-item" key={item.id}><span>◌</span><div><strong>{item.name}</strong><small>{new Date(item.createdAt).toLocaleString()} · {(item.audio.size / 1048576).toFixed(1)} MB</small></div><em>Pending upload</em></div>)}
          </div>
        </section>

        <section className="card jobs">
          <div className="section-heading"><div><span className="eyebrow">02 · Queue</span><h2>Consultations</h2></div><button className="text-button" onClick={() => refresh().catch(error => setMessage(error.message))}>Refresh ↻</button></div>
          {!online && <p className="muted">Connect to see server jobs and results.</p>}
          {jobs.length === 0 && online && <div className="empty">Uploaded recordings will appear here.</div>}
          <div className="job-list">{jobs.map(job => <button className={`job-row ${selectedId === job.id ? 'selected' : ''}`} key={job.id} onClick={() => setSelectedId(job.id)}>
            <span className="job-icon">♫</span><span className="job-info"><strong>{job.filename}</strong><small>{Math.round(job.audio_seconds)} sec · {job.language || 'Auto language'}</small></span>
            <span className={`status status-${job.status}`}>{job.status.replaceAll('_', ' ')}</span>
          </button>)}</div>
        </section>
      </div>

      <section className="card review">
        <div className="section-heading"><div><span className="eyebrow">03 · Review</span><h2>{selected ? selected.filename : 'Select a consultation'}</h2></div>{selected && <span className="review-state">{selected.status.replaceAll('_', ' ')}</span>}</div>
        {!selected ? <div className="empty">Choose a consultation above to listen and review its result.</div> : <>
          <audio controls src={`/api/jobs/${selected.id}/audio`} className="player" />
          {selected.result?.model && <p className="muted">Processed by {selected.result.model}.</p>}
          {selected.result && <section className="speaker-analysis">
            <h3>AI speaker and role guesses</h3>
            <p className="muted">Unverified model inference. Compare these labels with what you know about the conversation.</p>
            {selected.result.speaker_roles?.length ? <ul className="speaker-roles">
              {selected.result.speaker_roles.map(item => <li key={item.speaker_id}>
                <strong>{item.speaker_id}: {item.role}</strong>
                {item.evidence && <span>{item.evidence}</span>}
              </li>)}
            </ul> : <p className="muted">The model did not return speaker role guesses for this result.</p>}
            {selected.result.speaker_turns?.length ? <details>
              <summary>Inspect detected speaker turns ({selected.result.speaker_turns.length})</summary>
              <ol className="speaker-turns">{selected.result.speaker_turns.map((item, index) => <li key={`${item.speaker_id}-${index}`}>
                <strong>{item.speaker_id}</strong><span>{item.text}</span>
              </li>)}</ol>
            </details> : null}
          </section>}
          {selected.error && <p className="error">{selected.error}</p>}
          {selected.status === 'failed' && configured && <div className="callout">The recording is still saved on the server.
            <button className="primary" onClick={() => startProcessing(selected.id).then(refresh).catch(error => setMessage(error.message))}>Retry processing</button>
          </div>}
          {selected.status === 'awaiting_provider' && <div className="callout">The recording is safely on the server. Configure the backend API key to process it.
            {configured && <button className="primary" onClick={() => startProcessing(selected.id).then(refresh).catch(error => setMessage(error.message))}>Process now</button>}
          </div>}
          {canReview ? <><div className="transcript-grid"><label>Original transcript<textarea value={original} onChange={event => setOriginal(event.target.value)} rows={9} /></label>
            <label>English translation<textarea value={english} onChange={event => setEnglish(event.target.value)} rows={9} /></label></div>
            <p className="muted">Model output is a draft. Listen to the audio and correct both fields before approval. Timestamps and speaker labels will follow the doctor's agreed format.</p>
            <div className="review-actions"><button onClick={() => save(false)} disabled={busy}>Save draft</button><button className="primary" onClick={() => save(true)} disabled={busy}>Approve result</button>
              <a className="download" href={`/api/jobs/${selected.id}/export.txt`} download>Download text ↓</a></div></> :
            selected.status !== 'awaiting_provider' && <p className="muted">Result is not ready yet. This page checks for updates automatically.</p>}
        </>}
      </section>
      <p className="footnote">Development workspace · Use permitted test audio while patient consent, access, and retention rules are being finalized.</p>
    </main>
  </div>
}
