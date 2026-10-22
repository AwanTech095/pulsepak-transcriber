'use strict';
const data = JSON.parse(document.getElementById('review-data').textContent);
const saved = data.saved_review || {segments: [], role_mapping: {}};
const previous = new Map(saved.segments.map(s => [s.id, s]));
const player = document.getElementById('player'), rows = [], roleInputs = {};
let objectUrl = null, selectedFile = null, decoded = null, context = null, active = null, animation = null;
function element(tag, text) {const e = document.createElement(tag); if (text !== undefined) e.textContent = text; return e;}
function status(text) {document.getElementById('status').textContent = text;}
function stamp(seconds) {const ms = Math.round(seconds * 1000), whole = Math.floor(ms / 1000); return String(Math.floor(whole / 60)).padStart(2, '0') + ':' + String(whole % 60).padStart(2, '0') + '.' + String(ms % 1000).padStart(3, '0');}
function stopClip() {if (animation !== null) cancelAnimationFrame(animation); animation = null; if (active) {const node = active.node; active = null; node.stop();} for (const r of rows) r.row.classList.remove('active');}
function bounds(r) {return [r.start.valueAsNumber, r.end.valueAsNumber];}
function valid(r) {const [a, b] = bounds(r); return Number.isFinite(a) && Number.isFinite(b) && a >= 0 && b > a && (!decoded || b <= decoded.duration + 0.001);}
function refresh() {
 for (const r of rows) {r.play.disabled = !decoded || !valid(r); r.error.textContent = valid(r) ? '' : 'Use 0 <= start < end <= audio duration.';}
 document.getElementById('progress').textContent = rows.filter(r => r.speaker.checked && r.timing.checked).length + ' / ' + rows.length + ' segments confirmed. Times are seconds.';
}
document.getElementById('expected').textContent = 'Expected file: ' + (data.expected_audio_filename || 'not recorded') + '. Existing review checks are prefilled when available.';
document.getElementById('warnings').textContent = data.warnings.join('\n');
for (const speaker of [...new Set(data.segments.map(s => s.speaker))]) {
 const label = element('label', 'Speaker ' + speaker + ' role: '), select = element('select');
 for (const role of ['unknown', 'doctor', 'patient', 'attendant', 'other']) {const o = element('option', role); o.value = role; select.append(o);}
 select.value = saved.role_mapping[speaker] || 'unknown'; label.append(select); document.getElementById('roles').append(label); roleInputs[speaker] = select;
}
for (const segment of data.segments) {
 const prior = previous.get(segment.id), row = element('tr'), time = element('td'), play = element('button', 'Play selected interval');
 const r = {segment, row, play, error: element('small')};
 time.append(element('small', segment.id + ' | Provider: ' + stamp(segment.start) + ' - ' + stamp(segment.end)));
 for (const key of ['start', 'end']) {
  const label = element('label', key + ' '), input = element('input'); input.type = 'number'; input.min = '0'; input.step = '0.01'; input.style.width = '100px';
  input.value = String(prior?.['reviewed_' + key] ?? segment[key]); input.setAttribute('aria-label', key + ' seconds for ' + segment.id); r[key] = input;
  input.addEventListener('input', () => {stopClip(); r.timing.checked = false; refresh();}); label.append(input); time.append(label);
 }
 time.append(play, r.error); row.append(time, element('td', segment.speaker)); const checks = element('td');
 for (const [key, title] of [['speaker', 'Speaker correct'], ['timing', 'Selected timing correct']]) {
  const label = element('label'), input = element('input'); input.type = 'checkbox'; input.checked = prior?.[key + '_correct'] === true; r[key] = input;
  input.addEventListener('change', refresh); label.append(input, document.createTextNode(' ' + title)); checks.append(label);
 }
 const notes = element('td'); r.note = element('input'); r.note.type = 'text'; r.note.value = prior?.note || ''; r.note.setAttribute('aria-label', 'Note for ' + segment.id); notes.append(r.note); row.append(checks, notes);
 if (prior && !prior.timing_correct) row.style.borderLeft = '4px solid #b75a12';
 play.addEventListener('click', async () => {
  if (!decoded || !valid(r)) return; stopClip(); player.pause(); await context.resume();
  const [start, end] = bounds(r), node = context.createBufferSource(); node.buffer = decoded; node.connect(context.destination);
  const clockStart = context.currentTime; active = {node};
  node.onended = () => {if (active?.node === node) {active = null; if (animation !== null) cancelAnimationFrame(animation); animation = null; row.classList.remove('active'); status('Finished ' + segment.id + ' at scheduled end ' + stamp(end) + '.');}};
  node.start(0, start, end - start); // Audio engine schedules the exact duration, independent of timeupdate.
  function tick() {if (active?.node !== node) return; row.classList.add('active'); status('Playing ' + segment.id + ': ' + stamp(Math.min(end, start + context.currentTime - clockStart)) + ' / ' + stamp(end)); animation = requestAnimationFrame(tick);} tick();
 });
 rows.push(r); document.getElementById('segments').append(row);
 const details = element('details'), summary = element('summary', 'Provider reference: ' + segment.id), text = element('pre', segment.reference_text); text.dir = 'auto'; details.append(summary, text); document.getElementById('references').append(details);
}
const stop = element('button', 'Stop clip'); stop.addEventListener('click', stopClip); player.after(stop);
player.addEventListener('play', stopClip);
for (const [name, reference] of Object.entries(data.references)) {const details = element('details'), summary = element('summary', name === 'source' ? 'Preferred source (unaligned)' : 'English translation (unaligned)'), text = element('pre', reference.text); text.dir = 'auto'; details.append(summary, text); document.getElementById('references').append(details);}
document.getElementById('audio-file').addEventListener('change', async event => {
 stopClip(); player.pause(); document.getElementById('same-recording').checked = false;
 const file = event.target.files[0];
 if (selectedFile || (file && saved.audio_selection && (file.name !== saved.audio_selection.name || file.size !== saved.audio_selection.size))) {
  for (const r of rows) {r.speaker.checked = false; r.timing.checked = false;}
  for (const select of Object.values(roleInputs)) select.value = 'unknown';
 }
 selectedFile = file || null; decoded = null; if (objectUrl) URL.revokeObjectURL(objectUrl); objectUrl = file ? URL.createObjectURL(file) : null; player.src = objectUrl || ''; refresh();
 if (!file) return;
 status('Decoding audio for bounded clip playback...');
 try {
  context ||= new AudioContext(); const buffer = await context.decodeAudioData(await file.arrayBuffer());
  if (selectedFile !== file) return; decoded = buffer;
  status('Ready: ' + file.name + ' | ' + buffer.duration.toFixed(3) + ' seconds. Replay flagged intervals unchanged first.');
  if (data.expected_audio_filename && file.name !== data.expected_audio_filename) status('Filename differs. Confirm that this is the exact original recording.');
  refresh();
 } catch (error) {status('Cannot decode audio for precise clips. Use the original WAV recording or a timeline-preserving WAV copy.');}
});
document.getElementById('export').addEventListener('click', () => {
 if (!decoded || !document.getElementById('same-recording').checked) {status('Select and confirm the original recording first.'); return;}
 if (rows.some(r => !valid(r))) {status('Fix invalid start/end values before export.'); return;}
 const reviewed = rows.map(r => ({...r.segment, reviewed_start: bounds(r)[0], reviewed_end: bounds(r)[1], speaker_correct: r.speaker.checked, timing_correct: r.timing.checked, note: r.note.value}));
 for (let i = 1; i < reviewed.length; i++) if (reviewed[i].reviewed_start < reviewed[i - 1].reviewed_start) {status('Reviewed segment starts must stay in timeline order.'); return;}
 const overlaps = reviewed.filter((r, i) => i > 0 && r.reviewed_start < Math.max(...reviewed.slice(0, i).map(s => s.reviewed_end)) - 0.001).map(r => r.id);
 const result = {schema_version: 2, reviewed_at: new Date().toISOString(), diarization_response_sha256: data.diarization_response_sha256, text_alignment_status: 'not_performed', playback_method: 'web_audio_bounded_buffer', audio_selection: {name: selectedFile.name, size: selectedFile.size, duration: decoded.duration, same_recording_confirmed_by_reviewer: true}, role_mapping: Object.fromEntries(Object.entries(roleInputs).map(([k, v]) => [k, v.value])), overlapping_reviewed_segments: overlaps, segments: reviewed};
 const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], {type: 'application/json'})), a = element('a'); a.href = url; a.download = 'diarization-review-corrected.json'; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
 status('Review downloaded. Overlapping reviewed intervals: ' + overlaps.length + '. Do not trim genuine simultaneous speech just to remove overlap.');
});
refresh();
