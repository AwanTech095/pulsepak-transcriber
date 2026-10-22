# OpenAI transcriber: code-switching and diarization research

Checked against official OpenAI documentation: 16 October 2026.
The user selected OpenAI as the intended API provider and reported having a key.
No key was read, no paid request was made, and no provider code was changed.
The application still runs the existing Gemini adapter until implementation changes.

## Documented candidates

| Model | Role in the proposed evaluation | Documentation |
| --- | --- | --- |
| `gpt-transcribe` | Initial completed-recording transcription baseline; supports context, keyword and multiple-language hints | [Model](https://developers.openai.com/api/docs/models/gpt-transcribe) |
| `gpt-4o-transcribe-diarize` | Speaker-labeled recording comparison; an ASR model with built-in diarization | [Model](https://developers.openai.com/api/docs/models/gpt-4o-transcribe-diarize) |
| `gpt-4o-transcribe` | Existing separate adapter; useful optional regression comparison rather than the new default | [Workflow selection](https://developers.openai.com/api/docs/guides/transcription) |

The current workflow guide recommends `gpt-transcribe` for new file transcription
and identifies speaker labeling as a specialized capability. Account/model access
and billing are unverified; a key alone does not establish tested access.

## Code-switching: proposed core acceptance requirement

For PulsePak, the same speaker can switch Urdu, Punjabi and English within a
sentence. Preserve what was said, particularly medical terms, names, numbers and
negation. Keep original transcription separate from English translation. Do not
require the user to split the recording by language or treat a language change as
a speaker change. These are proposed product behaviors requiring evaluation.

`gpt-transcribe` accepts `languages` instead of singular `language`, alongside
context and keyword hints. Relevant keywords are hints, not words the model must
insert. Compare unhinted processing against multilingual hints; verify accepted
codes and output script. Documentation does not establish Urdu/Pakistani Punjabi
medical code-switch accuracy or Shahmukhi reliability for our recordings.
Source: [File transcription](https://developers.openai.com/api/docs/guides/speech-to-text).

## Diarization: proposed reviewed capability

Diarization separates speaker contributions. Mapping a speaker ID to doctor,
patient or attendant is a separate application decision; clinician review/manual
role assignment is proposed. Preserve unknown speakers and do not assume exactly
two participants. Existing Gemini role guesses are not OpenAI diarization evidence.

The diarization request uses `response_format="diarized_json"`. For recordings
longer than 30 seconds it requires a chunking strategy, such as `auto`. The response
contains speaker-labeled segments with start/end times. It does not support the
ordinary transcription `prompt` field or `timestamp_granularities`; segment timing
must not be presented as word alignment. Up to four optional known-speaker audio
references can be supplied, each 2–10 seconds. References are not needed for the
initial anonymous-speaker test.
Source: [Transcription API reference](https://developers.openai.com/api/reference/resources/audio/subresources/transcriptions/methods/create).

## Recommended pilot, not a final model selection

1. Use the same permitted recordings for both primary candidates. Include Urdu,
   Punjabi, English, within-sentence switches, English medical terms, negation,
   numbers, same-speaker language changes, interruptions, overlap and background noise.
2. Prepare human source transcripts and known speaker-turn annotations separately.
3. Score transcription and speaker assignment separately. Record speaker swaps,
   merged/split speakers, timing errors and lost words around switches. If reference
   timing supports it, define a diarization metric and overlap policy before scoring.
4. Record latency, failed/truncated results and usage/cost. Agree acceptable quality
   and latency before calling the route final; sample count/thresholds are not fixed.
5. Prefer one sufficient audio pass for the released workflow. If diarization quality
   is poor, keep the accurate text route and evaluate another diarization arrangement.
   Do not merge one model's text with another's timestamps without explicit alignment.

Proposed application flow: audio -> chosen transcription mode -> preserved source
text/speaker segments -> separate English translation -> editable review -> approval
and export. Translation remains independently tested; an English translation must
not overwrite the original. The documented audio-translations endpoint uses
`whisper-1`; a separately evaluated text-model translation stage is an alternative
proposal, not something the GPT transcription call automatically supplies.
Source: [Transcription workflow guide](https://developers.openai.com/api/docs/guides/transcription).

All testing and implementation remain pending. FHIR/patient-record dependencies
remain deferred under the user's standalone-feature scope.

## Practical diarization evaluation plan — proposed, 16 October

The first pilot can use the two developers as known participants in staged
consultations. Roles are scenario labels, not verified clinical credentials.

1. Record a clear two-person conversation with a single microphone in the intended
   position. Keep a private note of the participants and the actual speaker at each
   turn. One person prepares start/end intervals; the other checks them by listening.
   Mark overlap and unclear speech explicitly. Keep these references outside Git.
2. Test variants: one speaker switching languages, both speakers using the same
   languages, similar-sounding voices, background noise, interruptions/overlap,
   a third participant, and a longer conversation. Also include one-speaker audio
   so the model is not implicitly rewarded for always producing two speakers.
3. Obtain anonymous speaker segments from the diarization candidate. First test
   without known-speaker reference audio. Review exact output rather than assuming
   the API returns uncertainty, overlap or confidence fields.
4. Match the model's arbitrary speaker labels to reference participants across the
   recording before scoring; label spelling/order is not an accuracy criterion.
   Record merged speakers, one speaker split into multiple labels, turn swaps,
   timing-boundary errors, missed speech and invented speech. Check language-switch
   boundaries specifically. Review text accuracy independently of speaker accuracy.
5. Measure how much human correction is needed, processing time and usage. Have
   the advisor review representative results. Agree acceptance criteria after the
   pilot and verify them on separate recordings/speakers; do not tune and claim
   success on the same examples alone.

For the eventual UI, propose `Speaker 1`, `Speaker 2`, etc., with playback from
each segment. Let the reviewer map a speaker to doctor/patient/attendant/unknown
and correct individual misassigned segments. Store raw provider segments separately
from reviewed edits and include speaker corrections in versioned review. Do not
assume stable speaker IDs across separate recordings or manually uploaded chunks.

Role inference from the words spoken is optional assistance only. The initial
workflow should use reviewer confirmation; a patient's clinical questions or a
doctor's description of symptoms cannot alone establish the speaker's role.
Known-speaker audio references can be a later controlled experiment, not a
requirement to enroll every patient or an identity guarantee.

Release decision: if the pilot is useful and a held-out check meets agreed criteria,
offer editable speaker labels. Otherwise keep ordinary transcription available and
clearly mark speaker separation as experimental/unavailable while improving it.
