# Diarization and segment-timing milestone

The user deferred the longer translation evaluation and selected this next
milestone. Keep `gpt-4o-transcribe` plus the original prompt for preferred source
text, and `gpt-4.1-mini` for the tested English translation. Dictionary expansion
stays on hold. No app integration or provider replacement is part of this step.

## First check: review existing audio-derived speaker intervals

Earlier `gpt-4o-transcribe-diarize` tests already produced anonymous speaker labels
and segment times. Their poorer transcript script does not by itself tell us
whether speaker detection is good or bad. Evaluate that separately before using
the intervals with other text. The
[official API reference](https://developers.openai.com/api/reference/resources/audio/subresources/transcriptions/methods/create)
documents speaker segments, not word alignment, for this model.

Generate an offline review using the first saved diarization response and the
same recording's preferred source/translation as unaligned references:

```powershell
.\backend\.venv\Scripts\python.exe backend/review_diarization.py --diarized-response outputs/openai-smoke/20261016T184154Z-708d67e3/raw-response.json --source-transcript outputs/openai-transcribe/20261016T213504Z-1100f7ad/transcript.txt --english-transcript outputs/translation/20261017T172848Z-b46c5a2b/english-transcript.txt
```

The result is `outputs/diarization-review/<run-id>/review.html`. Open it by
double-clicking, choose the **same original recording** used in that diarization
test (recorded filename `dummy-rec1_wqgtgom3.wav`), and confirm the file selection.
Do not choose the later Urdu-English recording or a trimmed copy with shifted
timing. Historical tests did not record the audio hash, so the page cannot prove
identity from filename/size/duration. Review every interval against actual audio.

1. Play segments and check whether each voice consistently keeps its speaker ID.
2. Check boundaries for cut-off words, included other-speaker speech and missed
   turns. Record errors in the note field; leave uncertain checks unchecked.
3. Assign doctor/patient/attendant roles only if you know the speakers; unknown
   remains valid. An acoustic speaker is a voice, not a role: one person acting
   both roles is still one actual speaker. Do not assume exactly two speakers.
4. Download `diarization-review.json` into the review folder and report completion.
   Checks/roles are not autosaved; closing without export loses annotations.

### Boundary-review follow-up

The user confirmed all 23 speaker labels and flagged three boundaries that include
adjacent-speaker speech. The first page used the audio element's periodic
`timeupdate` event to stop clips; its delayed event can itself cause playback to
overrun. The revised page uses a decoded Web Audio buffer with an explicitly
scheduled clip duration. Replay the unchanged flagged intervals first to see
whether the issue persists before changing provider times.

Regenerate a page with prior checks/roles prefilled by adding
`--review-json <path-to-exported-review.json>` to the generation command. The
generator verifies the response hash and unchanged original segment evidence.
Select the same recording again and confirm it. Existing annotations are retained
on the initial matching filename/size selection; choosing a different audio file
clears confirmations. Filename/size is still not proof of audio identity.

If a boundary is still wrong, edit its start/end fields in seconds, play it again,
then check **Selected timing correct**. Editing a boundary clears its timing check.
Do not remove genuine simultaneous speech simply to make intervals disjoint.
Export **diarization-review-corrected.json**. It preserves provider `start/end`
and adds separate `reviewed_start/reviewed_end`; text alignment remains unperformed.
These annotations are a test reference for assessing automated timing, not an
automatic boundary-refinement result. No times were inferred from text.

The page plays a local file via the browser with no upload or network request.
It preserves the original provider response and exports annotations as a separate
file. Overlap is flagged, not removed. Times are provider estimates requiring
review, not verified ground truth. Anonymous labels are per recording, not global
identities; role mapping is reviewer input, not automatic clinical authentication.
If the browser cannot play the original format, use the original recording in a
compatible player; any converted copy used here must preserve the audio timeline.

## Subsequent steps, after reviewing this first check

- If the intervals are useful, test a new recording with the existing
  `backend/check_openai_diarization.py` using automatic language detection. That is
  one separate paid audio request; no such request is needed to review saved data.
- Evaluate linking preferred source text to audio turns. Do **not** attach the
  timestamps to preferred source paragraphs or translated paragraphs by index.
  Texts and segmentation differ. A possible subsequent trial is crop/transcribe
  actual audio turns with the preferred ASR, carrying absolute crop times; it
  must check clipped/overlapping speech, small-turn context loss and API cost.
  Another option is a dedicated diarization/alignment provider, evaluated
  independently rather than silently adding a GPU dependency.
- Translate validated source segments while preserving their stable IDs and
  audio-derived times. Do not ask a text translator to invent timings/roles.
- Integrate source/English editing, speaker corrections and playback only after
  those standalone outputs are reviewed.

This first artifact intentionally reports `text_alignment_status=not_performed`.
It is a review of diarization evidence, not completion of the combined pipeline.
No timestamped preferred-source or English transcript has yet been produced.
