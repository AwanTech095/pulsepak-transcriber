# Local speaker diarization: future standalone test

Saved 18 October 2026 at the user's request. Status: proposed experiment, not
installed, tested or integrated. Keep the accepted API transcription/translation
configuration unchanged. Latest decision: remove diarization from the prototype
after the live API result missed speaker turns. This local experiment remains
future work for instructor discussion. See [active plan](backend-completion-plan.md).

## Goal and candidate

Test whether Sherpa-ONNX offline speaker diarization can produce useful anonymous
speaker labels and start/end times on our PC without gated Hugging Face access.
Its documented setup offers segmentation and speaker embedding model downloads
from public GitHub releases and CPU examples. Downloads and installation are
still required. Check model licenses before distribution in a doctor's box.

- Official models/setup: https://k2-fsa.github.io/sherpa/onnx/speaker-diarization/models.html
- Segmentation downloads: https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-segmentation-models

VAD alone detects speech/silence; it does not identify recurring speakers.
Anonymous speaker labels also do not identify a doctor or patient. The reviewer
will map each speaker to Doctor, Patient, Other or Unknown.

## First milestone: intervals only

1. Record Windows/Python version, CPU, RAM and available GPU. Start with CPU;
   GPU support/performance on this machine has not been established.
2. Use a separate virtual environment for this experiment. Download the
   documented segmentation and embedding models; record versions, source links,
   licenses and file hashes. Do not alter the stable backend environment.
3. Run the same saved 56.68-second sample used in our existing tests. Resolve its
   audio path locally; do not commit consultation audio. Reference SHA256:
   `bcb6b46b04a2cc9ab399db6bbeda61b7ff03aa8e5b49b6c7e93208a9db26b47b`.
4. Preserve the original audio. Save any required resampled copy separately and
   record its sample rate/channels so timings remain relative to the original.
5. Save raw model output and normalized JSON containing start, end and anonymous
   speaker ID, plus model settings, audio hash and processing time. Validate
   finite times and `0 <= start < end <= audio duration`; preserve and flag
   overlapping speech rather than silently removing it.
6. Compare by listening against the manually corrected reference at
   `outputs/diarization-review/20261017T184010Z-80fd249f/reviewed-intervals.json`.
   Speaker letters may differ: compare voice consistency after matching labels,
   rather than requiring the model's A to equal the reference's A.

Record boundary errors, missed/extra speaker changes, speaker swaps, overlapping
speech handling, runtime and correction effort. Proposed first-test target:
consistent two-voice separation on this sample, no missed complete turns, and
most boundaries within 0.25 seconds of reviewed boundaries. Report failures
explicitly; this target is an experiment criterion, not proven product accuracy.
Do not hardcode alternating turns or exactly two speakers into the product.

## Separate milestone: attach the existing transcript

Local diarization gives intervals, not the rough words that our successful
GPT-mini exact-selection experiment used as anchors. Therefore it cannot replace
the complete tested workflow directly. Text-only GPT-mini cannot determine word
timings from anonymous intervals alone.

After interval quality is assessed, select and test an audio/text alignment bridge
that supports our Urdu/Punjabi/English recording, or use manual text assignment
for a clearly labelled prototype. No aligner is selected yet. Preserve the
accepted whole-recording source and English text; do not return to failed tiny
clip retranscription or invent word timing. Reuse exact-coverage/order validation
only once meaningful alignment evidence exists, with editable review controls.

Then test a second recording, including a longer consultation, before deciding
whether to integrate. One corrected sample does not establish general accuracy.

## Decision and cost

Proceed step by step: interval test, alignment test, user review, then a separate
backend integration decision. No package installation, download or API request
was performed while saving this plan.

Local inference has no OpenAI diarization request fee, but uses local compute and
may require an additional alignment step. Remaining API calls are still billed.
See [API alternatives and estimate](diarization-options-and-cost.md).

## API billing clarification

The same server-side OpenAI API key can authorize the planned four calls if its
project has access to those models/endpoints. Each call adds usage to the
associated organization/project; the owner pays through its API billing setup
(credits or its applicable billing arrangement). Separate model subscriptions or
four keys are not required. A key owned by another organization charges that
organization's billing, not whoever happens to run the script.

The previously discussed $0.20-$0.35 allowance per 7-10 minute consultation is
the estimated combined four-stage total, not a per-key or per-stage charge.
Actual usage, retries and billing determine the final cost. Only transcription
and English translation are currently integrated into the main backend.

- Authentication/usage attribution: https://developers.openai.com/api/reference/overview
- Billing controls: https://developers.openai.com/api/docs/guides/spend-limits
