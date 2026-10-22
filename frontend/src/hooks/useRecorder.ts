import { useCallback, useEffect, useRef, useState } from 'react'

type Recording = { blob: Blob; durationSec: number; mimeType: string }
type State = 'idle' | 'starting' | 'recording' | 'paused' | 'stopped'
const BARS = 26

export function useRecorder(maxSeconds = 3600, maxBytes = 25_000_000) {
  const [state, setState] = useState<State>('idle')
  const [elapsed, setElapsed] = useState(0)
  const [levels, setLevels] = useState<number[]>(Array(BARS).fill(.08))
  const [recording, setRecording] = useState<Recording | null>(null)
  const [error, setError] = useState('')
  const media = useRef<MediaRecorder | null>(null)
  const stream = useRef<MediaStream | null>(null)
  const context = useRef<AudioContext | null>(null)
  const animation = useRef(0)
  const timer = useRef(0)
  const accumulated = useRef(0)
  const resumedAt = useRef(0)
  const chunks = useRef<Blob[]>([])
  const bytes = useRef(0)
  const mounted = useRef(true)
  const session = useRef(0)

  const currentMs = () => accumulated.current + (media.current?.state === 'recording' ? performance.now() - resumedAt.current : 0)
  const cleanup = useCallback(() => {
    cancelAnimationFrame(animation.current)
    clearInterval(timer.current)
    stream.current?.getTracks().forEach(track => track.stop())
    context.current?.close().catch(() => undefined)
    stream.current = null; context.current = null
  }, [])
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false; session.current++
      if (media.current) {
        media.current.onstop = null; media.current.ondataavailable = null
        if (media.current.state !== 'inactive') media.current.stop()
      }
      cleanup()
    }
  }, [cleanup])

  const stop = useCallback(() => {
    if (!media.current || media.current.state === 'inactive') return
    accumulated.current = currentMs()
    setElapsed(Math.floor(accumulated.current / 1000))
    media.current.stop()
  }, [])

  const start = useCallback(async () => {
    if (media.current?.state === 'recording' || media.current?.state === 'paused') return
    const token = ++session.current
    setState('starting'); setError(''); setRecording(null)
    try {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') throw new Error('unsupported')
      const input = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
      if (!mounted.current || token !== session.current) { input.getTracks().forEach(track => track.stop()); return }
      stream.current = input
      const type = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'].find(mime => MediaRecorder.isTypeSupported(mime))
      const recorder = new MediaRecorder(input, type ? { mimeType: type } : undefined)
      media.current = recorder; chunks.current = []; bytes.current = 0; accumulated.current = 0
      recorder.ondataavailable = event => {
        if (event.data.size) { chunks.current.push(event.data); bytes.current += event.data.size }
        if (bytes.current >= maxBytes - 100_000 && recorder.state !== 'inactive') stop()
      }
      recorder.onstop = () => {
        if (mounted.current && token === session.current) {
          setRecording({ blob: new Blob(chunks.current, { type: recorder.mimeType }),
            durationSec: accumulated.current / 1000, mimeType: recorder.mimeType })
          setState('stopped')
        }
        cleanup()
      }
      recorder.onerror = () => { setError('Recording stopped unexpectedly. Check the captured audio before sending.'); stop() }
      // The waveform is visual only; recording remains usable if analysis is unavailable.
      try {
        const ctx = new AudioContext()
        context.current = ctx
        const analyser = ctx.createAnalyser()
        analyser.fftSize = 128
        ctx.createMediaStreamSource(input).connect(analyser)
        const draw = () => {
          if (!mounted.current || token !== session.current) return
          if (media.current?.state === 'recording') {
            const data = new Uint8Array(analyser.frequencyBinCount)
            analyser.getByteFrequencyData(data)
            setLevels(Array.from({ length: BARS }, (_, i) => Math.max(.08, data[i * 2] / 255)))
          }
          animation.current = requestAnimationFrame(draw)
        }
        animation.current = requestAnimationFrame(draw)
      } catch { /* No waveform does not prevent recording. */ }
      resumedAt.current = performance.now()
      recorder.start(1000); setState('recording'); setElapsed(0)
      timer.current = window.setInterval(() => {
        const seconds = currentMs() / 1000
        setElapsed(Math.floor(seconds))
        if (seconds >= maxSeconds) stop()
      }, 250)
    } catch (err) {
      cleanup()
      if (mounted.current && token === session.current) {
        setState('idle')
        setError(err instanceof DOMException && err.name === 'NotAllowedError' ?
          'Microphone access was blocked. Allow it in your browser or upload an audio file.' :
          'Microphone is unavailable. Use a supported browser on localhost or upload an audio file.')
      }
    }
  }, [cleanup, maxBytes, maxSeconds, stop])

  const pause = () => {
    if (media.current?.state !== 'recording') return
    accumulated.current = currentMs(); media.current.pause()
    setState('paused'); setLevels(Array(BARS).fill(.08))
  }
  const resume = () => {
    if (media.current?.state !== 'paused') return
    resumedAt.current = performance.now(); media.current.resume(); setState('recording')
  }
  const reset = () => {
    session.current++
    if (media.current) {
      media.current.onstop = null; media.current.ondataavailable = null
      if (media.current.state !== 'inactive') media.current.stop()
    }
    cleanup(); media.current = null; setState('idle'); setRecording(null); setElapsed(0); setError('')
  }
  return { state, elapsed, levels, recording, error, start, pause, resume, stop, reset }
}
