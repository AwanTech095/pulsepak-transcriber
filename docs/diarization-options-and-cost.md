# Diarization choices and four-step API estimate

Future experiment: [local speaker diarization test plan](local-speaker-diarization-test-plan.md).

18 October 2026. Discussion only; no diarization backend/provider installed or
integrated. User rejects spending time on gated Hugging Face setup for deadline.

## Local alternative without Hugging Face token in documented setup

Sherpa-ONNX offline diarization documents segmentation and embedding model
downloads directly from GitHub releases, plus CPU inference examples. Thus gated
Hugging Face token access is not universally required for local diarization.
This still needs packages, model downloads and testing; it is not zero setup.

- https://k2-fsa.github.io/sherpa/onnx/speaker-diarization/models.html
- https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-segmentation-models

Use a diarization pipeline, not VAD alone: VAD identifies speech versus silence,
not recurring speaker identity. Reviewer role mapping remains separate. Local
interval-only output also lacks the rough words used by our tested text matching;
an audio/text alignment bridge still needs validation. No local candidate is
selected or tested in this project yet.

## Four-step API cost estimate

Current official sources:

- https://developers.openai.com/api/docs/pricing
- https://developers.openai.com/api/docs/models/gpt-4o-transcribe-diarize
- https://developers.openai.com/api/docs/models/gpt-4.1-mini

Rates used: audio models $2.50/M input and $10/M output; mini text $0.40/M input
and $1.60/M output, uncached. OpenAI quotes approximate per-minute prices for
plain transcription, but our saved diarized JSON has substantial output tokens.
Do not assume its cost equals the plain-transcription minute estimate.

Actual saved sample usage, 56.68 seconds:

| Stage | Input tokens | Output tokens | Estimated USD |
| --- | ---: | ---: | ---: |
| Preferred ASR, accepted backend run | 965 | 250 | 0.0049125 |
| Earlier diarization response | 842 | 1688 | 0.018985 |
| English translation | 515 | 191 | 0.0005116 |
| Exact text assignment | 2348 | 851 | 0.0023008 |

These come from separate saved test calls for the same recording, not an already
integrated four-stage live job. Linear duration scaling gives:

| Stage | 7 minutes, USD | 10 minutes, USD |
| --- | ---: | ---: |
| ASR | 0.0364 | 0.0520 |
| Diarization | 0.1407 | 0.2010 |
| Translation | 0.0038 | 0.0054 |
| Text assignment | 0.0170 | 0.0244 |
| Total | about 0.20 | about 0.28 |

Planning allowance about $0.20-$0.35 per 7-10 minute consultation, not a ceiling.
Assumes comparable speaking/turn density; boilerplate/overlap/different scripts
change token counts. Excludes hosting, taxes, regional uplifts and retries. Longer
recordings/batching remain untested. Provider usage/billing is final; these are
calculations, not invoices. Machine-readable arithmetic and exact assumptions
saved locally at outputs/four-stage-cost-estimate.json. No currency conversion used.

For the deadline, recommendation is to finish the already evaluated API-provider
direction if this budget is acceptable, leaving local diarization optimization
for later. This remains a recommendation; user has not selected the next provider
or authorized automatic resumption of GPT diarization integration.
