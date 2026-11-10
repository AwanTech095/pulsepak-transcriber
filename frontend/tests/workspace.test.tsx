import { test } from 'node:test'
import assert from 'node:assert/strict'
import { renderToStaticMarkup } from 'react-dom/server'
import { CapturePanel, ReviewPanel, ClinicalPage } from '../src/App'
import { AppShell } from '../src/components/AppShell'
import type { Workspace } from '../src/hooks/useWorkspace'
import './offline.test'
import './service-worker.test'
import './clinical.test'

// Static rendering verifies the safeguards exposed by the redesigned controls.
// Browser events, MediaRecorder and IndexedDB still require the manual walkthrough.
function workspace(overrides: Partial<Workspace> = {}): Workspace {
  return {
    consent: false, localReady: true, busy: false, online: true, language: 'auto',
    rec: { state: 'idle', elapsed: 0, levels: [], error: '' },
    jobs: [], capture: null, submitted: null, draftSaved: false,
    config: { configured: true }, player: { current: null },
    canReview: true, dirty: false, stale: false, deleting: false,
    original: 'Source transcript', english: 'English transcript',
    revision: 2, reviewVersion: 4, exportRevision: 2, exportRevisions: [1, 2],
    selected: { id: 'test-recording', filename: 'synthetic.wav', status: 'needs_review', audio_available: true },
    ...overrides,
  } as Workspace
}
function button(html: string, label: string) {
  const match = [...html.matchAll(/<button\b[^>]*>[\s\S]*?<\/button>/g)].find(item =>
    item[0].replace(/<[^>]+>/g, '').includes(label))
  assert.ok(match, `Missing button: ${label}`)
  return match[0]
}
const capture = (w: Workspace) => renderToStaticMarkup(<CapturePanel w={w} openReview={() => {}} />)
const review = (w: Workspace) => renderToStaticMarkup(<ReviewPanel w={w} />)

test('microphone and file input require consent and initialized local storage', () => {
  for (const state of [{ consent: false }, { consent: true, localReady: false }]) {
    const html = capture(workspace(state))
    assert.match(button(html, 'Start recording'), /disabled=""/)
    assert.match(html, /<input[^>]*type="file"[^>]*disabled=""/)
  }
  const html = capture(workspace({ consent: true }))
  assert.doesNotMatch(button(html, 'Start recording'), /disabled=/)
  assert.doesNotMatch(html.match(/<input[^>]*type="file"[^>]*>/)![0], /disabled=/)
})

test('active recording provides pause and finish without file replacement', () => {
  const w = workspace({ consent: true })
  w.rec = { ...w.rec, state: 'recording', elapsed: 8 }
  const html = capture(w)
  assert.ok(button(html, 'Pause'))
  assert.ok(button(html, 'Stop and finish'))
  assert.doesNotMatch(html, /type="file"/)
  assert.match(html, /00:08/)
})

test('completed draft waits for durable device save before sending', () => {
  const w = workspace({ capture: { id: 'current', audio: new Blob(['test']), name: 'test.wav',
    language: 'auto', consent: true, durationSec: 3, source: 'uploaded' } })
  assert.match(button(capture(w), 'Send for transcription'), /disabled=""/)
  assert.doesNotMatch(button(capture({ ...w, draftSaved: true }), 'Send for transcription'), /disabled=/)
  assert.ok(button(capture({ ...w, draftSaved: true, online: false }), 'Queue for transcription'))
})

test('failed device save stays unsent and offers a retry', () => {
  const html = capture(workspace({ draftSaveError: 'Device quota exceeded', draftSaved: false,
    capture: { id: 'current', audio: new Blob(['test']), name: 'unsaved.wav',
      language: 'auto', consent: true, durationSec: 3, source: 'uploaded' } }))
  assert.match(html, /Draft not saved/)
  assert.match(html, /Device quota exceeded/)
  assert.ok(button(html, 'Retry save'))
  assert.match(button(html, 'Send for transcription'), /disabled=""/)
  assert.doesNotMatch(html, /Draft saved on this device/)
})

test('unsaved edits can save but cannot approve, export or delete', () => {
  const html = review(workspace({ dirty: true }))
  assert.doesNotMatch(button(html, 'Save draft'), /disabled=/)
  for (const label of ['Approve saved revision', 'Download TXT', 'Formatted HTML', 'Delete recording'])
    assert.match(button(html, label), /disabled=""/)
  assert.match(html, /Unsaved changes/)
})

test('unsaved clinical changes prevent deleting the recording', () => {
  assert.match(button(review(workspace({ clinicalDirty: true })), 'Delete recording'), /disabled=""/)
})

test('transcript review links to a separate clinical page without embedding the draft', () => {
  const html = review(workspace())
  assert.ok(button(html, 'Open clinical draft'))
  assert.doesNotMatch(html, /aria-label="Clinical draft"|Clinical sections|Consultation summary/)
})

test('clinical page provides a recording selector without duplicating the transcript editor', () => {
  const html = renderToStaticMarkup(<ClinicalPage w={workspace()} openTranscript={() => {}} />)
  assert.match(html, /aria-label="Clinical draft recording"/)
  assert.match(html, /View transcript/)
  assert.match(html, /aria-label="Clinical draft"/)
  assert.doesNotMatch(html, /Conversation transcript|aria-label="Original transcript"|aria-label="Speaker detection"/)
})

test('sidebar exposes clinical draft as its own active page', () => {
  const html = renderToStaticMarkup(<AppShell view="clinical" onNavigate={() => {}} reviewCount={0} connected offline={false}
    search="" setSearch={() => {}} refresh={() => {}} disabled={false}>Clinical page</AppShell>)
  assert.match(button(html, 'Clinical draft'), /aria-current="page"/)
  assert.doesNotMatch(button(html, 'Reviews'), /aria-current=/)
})

test('stale review retains text and requires reload before writes or exports', () => {
  const html = review(workspace({ stale: true, original: 'Retain my local edits' }))
  assert.match(html, /Retain my local edits/)
  assert.match(html, /newer review is saved/)
  for (const label of ['Save draft', 'Approve saved revision', 'Download TXT', 'Formatted HTML'])
    assert.match(button(html, label), /disabled=""/)
  assert.doesNotMatch(button(html, 'Reload saved text'), /disabled=/)
})

test('saved review exposes earlier revision export and separate approval', () => {
  const html = review(workspace())
  assert.doesNotMatch(button(html, 'Approve saved revision'), /disabled=/)
  assert.doesNotMatch(button(html, 'Download TXT'), /disabled=/)
  assert.match(html, /1 \(earlier\)/)
  assert.match(html, /2 \(current\)/)
  assert.match(html, /dir="auto"/)
  assert.match(html, /aria-label="Speaker detection"/)
})

test('missing audio still permits text review and export, without broken player', () => {
  const w = workspace()
  w.selected = { ...w.selected!, audio_available: false }
  const html = review(w)
  assert.doesNotMatch(html, /<audio/)
  assert.match(html, /Audio is unavailable/)
  assert.doesNotMatch(button(html, 'Download TXT'), /disabled=/)
})

test('failed translation preserves source read-only and offers explicit retry', () => {
  const w = workspace({ canReview: false, revision: null, reviewVersion: null })
  w.selected = { ...w.selected!, status: 'failed', result: {
    original_text: 'Source transcript', english_text: '', model: 'test', segments: [] } }
  const html = review(w)
  assert.doesNotMatch(button(html, 'Retry processing'), /disabled=/)
  assert.match(html, /<textarea[^>]*disabled=""/)
  assert.doesNotMatch(html, /Approve saved revision|Download TXT/)
})
