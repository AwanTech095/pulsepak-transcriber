import { useEffect, useRef, useState, type RefObject } from 'react'
import { assignSpeakerRoles, getSpeakerRun, runDiarization, type SpeakerRun } from '../api'

function time(seconds: number) {
  return `${Math.floor(seconds / 60).toString().padStart(2, '0')}:${(seconds % 60).toFixed(2).padStart(5, '0')}`
}

export function DiarizationPanel({ jobId, available, configured, disabled = false, player }: {
  jobId: string; available: boolean; configured: boolean; disabled?: boolean; player: RefObject<HTMLAudioElement | null>
}) {
  const [run, setRun] = useState<SpeakerRun | null>(null)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [refreshKey, refresh] = useState(0)
  const until = useRef<number | null>(null)
  const mutation = useRef(0)
  const mutating = useRef(false)
  const active = run?.status === 'queued' || run?.status === 'processing'
  useEffect(() => {
    let current = true
    const load = () => {
      if (mutating.current) return
      const epoch = mutation.current
      getSpeakerRun(jobId).then(value => {
        if (current && epoch === mutation.current) setRun(value)
      }).catch(err => { if (current && epoch === mutation.current) setMessage(err.message) })
    }
    load()
    const interval = window.setInterval(load, 3000)
    return () => { current = false; clearInterval(interval) }
  }, [jobId, refreshKey])
  useEffect(() => {
    const current = player.current
    if (!current) return
    const stop = () => {
      if (until.current !== null && current.currentTime >= until.current) { current.pause(); until.current = null }
    }
    const paused = () => { until.current = null }
    const seeked = () => { if (until.current !== null && current.currentTime > until.current) until.current = null }
    current.addEventListener('timeupdate', stop)
    current.addEventListener('pause', paused)
    current.addEventListener('seeked', seeked)
    return () => {
      current.removeEventListener('timeupdate', stop); current.removeEventListener('pause', paused)
      current.removeEventListener('seeked', seeked); until.current = null; current.pause()
    }
  }, [jobId, available, player])
  async function start() {
    if (mutating.current) return
    mutation.current++; mutating.current = true
    setBusy(true); setMessage('')
    try { setRun(await runDiarization(jobId, run?.status === 'failed')) }
    catch (err) { setMessage((err as Error).message) }
    finally { mutating.current = false; setBusy(false) }
  }
  async function assign(speaker: string, role: string) {
    if (!run?.run_id || !run.version || mutating.current) return
    mutation.current++; mutating.current = true
    setBusy(true); setMessage('')
    try { setRun(await assignSpeakerRoles(jobId, run.run_id, run.version, { ...run.roles, [speaker]: role })) }
    catch (err) { setMessage((err as Error).message); refresh(value => value + 1) }
    finally { mutating.current = false; setBusy(false) }
  }
  async function play(start: number, end: number) {
    const current = player.current
    if (!current) return
    try {
      current.currentTime = start; until.current = end
      await current.play()
    } catch { setMessage('Audio could not play. Load the player and try the interval again.') }
  }
  function download() {
    if (!run) return
    const url = URL.createObjectURL(new Blob([JSON.stringify(run, null, 2)], { type: 'application/json' }))
    const link = document.createElement('a')
    link.href = url; link.download = `${jobId}-speakers.json`; link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  const count = run?.speakers?.length ?? 0
  return <section className="speaker-panel" aria-label="Speaker detection">
    <div className="speaker-heading"><h3>Speaker detection</h3></div>
    {message && <p className="banner warning" role="status">{message}</p>}
    {run?.error && <p className="banner bad">{run.error}</p>}
    {!run && !message && <p className="mut small">Loading speaker service…</p>}
    {(run?.status === 'not_started' || run?.status === 'failed') && <div className="speaker-start">
      <button className="btn s" disabled={busy || disabled || !available || !configured} onClick={start}>{busy ? 'Starting…' : run.status === 'failed' ? 'Retry speaker detection' : 'Run speaker detection'}</button>
    </div>}
    {!available && <p className="mut small">Stored audio is unavailable; speaker detection cannot run.</p>}
    {active && <p className="state info" role="status">{run.status === 'queued' ? 'Queued for speaker detection' : 'Detecting speakers…'}</p>}
    {run?.status === 'completed' && <>
      <div className="speaker-summary"><b>{count} detected speaker{count === 1 ? '' : 's'} · {run.segments?.length ?? 0} intervals</b>
        <span>{run.elapsed_seconds != null ? `${run.elapsed_seconds}s processing` : ''}</span></div>
      {count < 2 && <p className="banner warning">Only one speaker detected.</p>}
      <div className="speaker-roles">{run.speakers?.map(speaker => <label key={speaker.id}><b>{speaker.label}</b><span>Assigned role</span>
        <select aria-label={`${speaker.label} role`} value={run.roles?.[speaker.id] ?? 'unknown'} disabled={busy || disabled}
          onChange={event => assign(speaker.id, event.target.value)}>
          <option value="unknown">Unassigned</option><option value="doctor">Doctor</option><option value="patient">Patient</option><option value="other">Other</option>
        </select></label>)}</div>
      <div className="speaker-segments">{run.segments?.map(segment => {
        const speaker = run.speakers?.find(item => item.id === segment.speaker)
        const role = run.roles?.[segment.speaker]
        return <article key={segment.id} className="speaker-segment"><div><b>{speaker?.label ?? segment.speaker}{role && role !== 'unknown' ? ` · ${role} (assigned)` : ''}</b>
          <button className="link" disabled={!available || disabled} onClick={() => play(segment.start, segment.end)}>Play {time(segment.start)}–{time(segment.end)}</button></div>
          {segment.overlap && <small className="speaker-overlap">Possible overlapping speech</small>}<p dir="auto">{segment.text || '[No text returned]'}</p></article>
      })}</div>
      <div><button className="btn s" onClick={download}>Download speaker JSON</button></div>
    </>}
  </section>
}
