# PulsePak Transcriber — Updated progress and next steps

Updated: 2 October 2026

This file records model experiments, user-reported tests, and the current application prototype. The intended product has three paths: an API-backed main application, an optional personal/dedicated Whisper/Qwen setup service, and offline capture with later synchronization. This document supersedes earlier sections below where they describe the application as future work; the Colab and GPU research history remains useful context. `implementation/README.md` still describes the agreed target workflow and should be reconciled with this prototype status.

## 1. Project objective

Build a consultation transcription prototype supporting **Urdu, Pakistani Punjabi, and English/mixed speech**, with:

- The original-language transcript. Shahmukhi for Pakistani Punjabi is preferred, but has not been reliably achieved by the tested models.
- An English translation that conveys meaning rather than Romanizing the original words.
- Audio playback, transcript review/editing, and downloads in the local prototype.
- A main API-backed processing route for the doctor portal, plus an optional personal/dedicated Whisper/Qwen GPU setup service and offline recording with later synchronization.

Current recordings are public/test samples. Doctor-conversation data and representative medical evaluation remain pending. Songs are useful stress tests but do not establish performance on consultations.

## 2. Repository and development setup

- Repository: [AwanTech095/pulsepak-transcriber](https://github.com/AwanTech095/pulsepak-transcriber).
- Project folders, initial README, setup documentation, and Python environment were created.
- Python environment: `backend/.venv`; commands can use its Python directly without terminal activation.
- Backend code uses Python/FastAPI; the local doctor workspace is React/TypeScript with Vite.
- The running prototype is available locally at `http://127.0.0.1:5173/`, with its API on `127.0.0.1:8001`.
- Check `git status` before assuming recent implementation changes or notebook artifacts have been pushed to GitHub.

## 3. Hosting decisions

| Option | What happened / current position |
| --- | --- |
| Modal | Authentication was completed, but the payment-method requirement was rejected. A wrapper exists locally; no service was deployed. |
| Hugging Face | An account was created and hosting options were explored. No hosted endpoint was established. |
| Kaggle | GPU access was locked behind verification that the user did not want to complete. This route was set aside. |
| Google Colab | Selected for manually started GPU experiments. The operator uploads files, runs cells, and downloads outputs. |
| University GPU | Access and hosting permission are still unconfirmed. Intended later home for automatic Whisper processing. |

Colab is being used interactively. We have not implemented an automatic notebook-start API, public tunnel, or always-on Colab worker. The application-to-university-server connection remains future work.

## 4. Whisper implementation and experiments

### Original model and service

The initial model was **Whisper large-v3-turbo** through `faster-whisper`. A portable service implementation was built with authenticated health/transcription endpoints, bounded audio decoding, upload validation, temporary-file cleanup, timing metadata, and a single-worker guard.

This service implementation is local; it has not been verified as a remotely deployed university GPU API. The earlier Modal deployment instructions describe a historical plan.

### Manual Colab notebook

The main notebook is [manual_colab.ipynb](notebooks/manual_colab.ipynb). It accepts a recording directly or a job ZIP exported by the local workspace.

Changes made during testing:

1. Started with original-language transcription.
2. Switched from turbo to **large-v3** when English translation became a requirement; turbo is not trained for translation.
3. Added separate original transcript and English-translation passes using the same loaded model.
4. Matched the user's earlier test settings: CUDA, `float16`, original audio input, `beam_size=5`, `vad_filter=True`, and no explicit temperature override.
5. Earlier manual notebook iterations defaulted direct upload to `pa`. The **new combined pipeline** defaults Whisper transcription and translation to `ur`, as requested after user testing. The older notebook remains a comparison artifact.
6. Added an optional structured `initial_prompt` experiment alongside the baseline translation, preserving all outputs separately.

The current notebook runs three passes when the prompt experiment is enabled: transcription, unprompted translation, and prompted translation. It exports combined JSON and separate text files. The current generated notebook defaults to **3600 seconds / 25 MB**; the application's older upload/import limits remain separate and shorter.

### Findings from user testing

- Whisper has run successfully on multiple recordings in Colab, including a multi-minute Punjabi song.
- Some Punjabi recordings were identified as Urdu under auto/different language settings.
- Forcing `pa` produced Gurmukhi on some samples. Gurmukhi is a Punjabi script, not Hindi; it does not meet the preferred Pakistani Shahmukhi output requirement.
- Direct English translation sometimes worked, sometimes returned Romanized Punjabi, and sometimes mixed the two within one recording.
- Matching the earlier inference settings did not consistently resolve this.
- Adding the structured Whisper prompt also did not resolve the reported translation failure.
- On the user's Pasoori song test, Whisper produced a useful original transcription while its English translation failed. This is a qualitative report; no saved reference transcript, error score, or runtime measurement was supplied.

Whisper's `initial_prompt` supplies decoder context; it is not equivalent to a chat model's instruction-following prompt. Its translation pass still processes the audio. Neither `task="translate"` nor an English output label proves the result is English or semantically correct.

## 5. TransLynx experiment

A separate [translynx_colab.ipynb](notebooks/translynx_colab.ipynb) was created for:

`Ghost3454/translynx-pakistani-punjabi-whisper-small`

- Uses the model's saved generation settings for Pakistani Punjabi/Shahmukhi transcription.
- Preserves its internal Urdu language token, as documented by the model author.
- Processes longer recordings in consecutive 25-second chunks rather than silently limiting input to the first 30 seconds.
- Exports text and JSON with chunk boundaries, timing, and runtime metadata.
- Does not add English translation; chunk boundaries are not precise word timestamps.

**Latest user feedback:** TransLynx was tested and did not work satisfactorily on the user's recordings. No detailed error analysis or measured score has been recorded. It is not selected for the initial path.

## 6. Separate text-translation experiment

The notebook [text_translation_colab.ipynb](notebooks/text_translation_colab.ipynb) uses:

`Qwen/Qwen3-4B-Instruct-2507`

It accepts original-transcript TXT or result JSON from the Whisper/TransLynx notebooks, then generates candidate English text using a structured translation instruction. It preserves the input, previous result, chunk outputs, and model/runtime metadata.

For combined Whisper JSON it deliberately reads `transcription.text`, not the failed translation. TXT input uses whatever text the user supplies. Long text is split without silently dropping source characters, although chunk boundaries can lose context.

**Latest user feedback:** the Qwen step worked on a submitted transcript after Whisper's direct translation had returned Romanized output. This supports using it as a fallback on the tested sample; translation quality has not been measured broadly.

The selected **optional self-hosted service** path for further evaluation is:

```text
Audio → Whisper large-v3 original transcript (`ur` default)
      → Whisper direct English translation
      → language check → keep Whisper English or translate original with Qwen
      → preserve both candidates → human review
```

The new [pipeline_colab.ipynb](notebooks/pipeline_colab.ipynb) combines Whisper and conditional Qwen in one manual Colab session. A 4.428-second recording exercised the keep-Whisper path; a 209.304-second Pasoori recording exercised the Roman Punjabi detection and Qwen fallback path. The older notebooks remain for comparison. The pipeline is not connected to the application or a GPU server. Translation can carry forward recognition errors, and fluent English can still have the wrong meaning. Outputs remain marked for human review.

## 7. SeamlessM4T comparison

**Meta SeamlessM4T v2 Large** was investigated as a possible single model for Urdu/Punjabi transcription and English translation.

- Urdu text support uses Arabic script.
- Documented Punjabi text support uses Gurmukhi, so it does not directly establish Shahmukhi output support.
- Accuracy on Pakistani dialects and mixed Urdu/Punjabi/English must be tested.
- A separate [seamless_colab.ipynb](notebooks/seamless_colab.ipynb) was built for comparison. **Latest user test:** when given the Pasoori song, it returned unusable output while Whisper transcribed that sample usefully. This is a sample-level result, not proof about all long audio or dialects. The notebook's 20-second windows cover the entire recording, so the observed failure should not be attributed simply to a file-length limit. SeamlessM4T is not selected for the initial path.

BuzzASR Punjabi was also discussed, but its Punjabi-specific scope does not satisfy the desired single-model Urdu-and-Punjabi requirement.

## 8. Application implementation: local Gemini prototype

A separate React/TypeScript and FastAPI doctor workspace is now implemented under `frontend/` and `backend/main_app/`. It is a local, single-user prototype, not a hosted or clinic-ready portal.

Implemented workflow:

1. Record from the browser microphone or select an audio file; choose Urdu, Pakistani Punjabi, or English as the language hint (Urdu is the default).
2. Save recordings to the browser's IndexedDB queue. When connected, upload them to the local API; failed uploads remain queued on the device. The page also has a manual **Sync now** action and shows server jobs.
3. The API validates and decodes the recording, stores the audio and job metadata locally in SQLite, then queues model processing. Upload and inference are separate states.
4. Gemini processes audio through the backend. The current provider is `gemini-3.8-flash`, with bounded retries and fallback to `gemini-3.7-flash`, then `gemini-3.5-flash`, on HTTP 429 or 503 only. Other errors stop without model fallback. The result records the model that answered and the number of interaction attempts. Failed server jobs can be manually retried without uploading the audio again.
5. Review the original-language transcript and English translation alongside audio playback; inspect Gemini's unverified speaker-turn and doctor/patient/other/unknown role guesses; edit, save a draft, approve, and download text.

The app keeps the Gemini API key on the backend, stores recordings under the local `data/main_app/` directory, and marks model output for human review. MP4 inputs are decoded and converted to mono 16 kHz WAV before provider submission. The API accepts files up to 25 MB and 3600 seconds. The backend currently runs one Gemini job at a time. The frontend checks for job updates periodically.

To run locally, start the backend from the repository root with `backend/.venv` Python and `backend/run_main_app.py --gemini`; the API prompts for the Gemini key without echoing it. In a second terminal, run `npm run dev` from `frontend/` and open `http://127.0.0.1:5173/`. In PowerShell, use `npm.cmd run dev` if the `npm` script is blocked by execution policy.

### Current Gemini timing observations

These are user-test results recorded by the local prototype. Gemini processing time includes the provider request and any retry/fallback attempts; these measurements do not separate upload, queue wait, provider wait, or inference time.

| Audio duration | Model that returned a result | Attempts | Reported Gemini processing time |
| ---: | --- | ---: | ---: |
| 5.8 s | `gemini-3.8-flash` | 1 (pre-fallback timing field) | 8.7 s |
| 3.7 s | `gemini-3.7-flash` | 5 | 68.3 s |
| 445.5 s | `gemini-3.5-flash` | 7 | 140.4 s |

The later jobs followed transient 503/429 failures on preferred models. The short clip taking over a minute indicates that model retries and service availability can dominate runtime; the long recording taking about 2 minutes 20 seconds also reflects the greater audio workload. These are a few runs, not a latency guarantee or a representative medical benchmark. Deployment may reduce local queueing and upload overhead, but it cannot guarantee faster responses from Google's model service. Gemini 3.x thinking can also add latency; any change to its settings must be checked against transcript quality. Google recommends bounded exponential backoff for transient errors ([troubleshooting guide](https://ai.google.dev/gemini-api/docs/troubleshooting)).

### Prototype boundaries and outstanding work

- Offline capture and later upload are implemented with browser storage and a service worker, but recovery, storage exhaustion, browser shutdown, device loss, and real-world offline behavior still need systematic testing on target devices.
- The app is loopback-only, unauthenticated, and single-user. It is not deployed or ready for real patient data. Consent, access control, retention, encryption, clinic accounts, and production operations remain to be designed.
- Gemini now receives an explicit request to separate speaker turns and tentatively infer doctor/patient roles from conversational evidence. These are model guesses that need comparison with known speakers; no word/segment timestamps or verified identities are produced. The doctor must confirm the report layout and timing standard; do not infer missing timestamps.
- Audio from real doctor consultations has not yet been validated. Current successful runs establish that the end-to-end prototype can process and review audio, not clinical transcription/translation accuracy.
- The earlier `gpt-4o-transcribe` adapter in `backend/transcriber/providers.py` remains a separate prototype/candidate and has not made a live request here. The current browser app uses Gemini; the provider can be replaced or compared later without treating either model choice as final.
- The optional local/dedicated Whisper large-v3 plus conditional Qwen path remains a separate manual Colab experiment. It is not wired to this app or deployed on a GPU server.

## 9. Validation completed and its limits

Local checks have exercised audio decoding, duration/upload limits, Unicode handling, notebook syntax, full-audio chunk coverage, model-call settings, separate output preservation, job/result matching, and text input/chunking behavior. The current Gemini app adapter has mocked coverage for inline audio, uploaded files, MP4-to-WAV conversion, transient-error fallback, stopping on non-retryable errors, and manual job retry. Its latest targeted run passed **10 tests**, and the frontend production build completed successfully.

Most inference tests use stub models and do not establish linguistic quality. Real Colab results were provided by the user. Public hosting, representative doctor data, reproducible quality scores, and a production deployment remain unverified.

## 10. Optional self-hosted model path and combined Colab experiment

**Component 1 status: complete for the agreed manual research/prototype scope.** Model candidates were explored, Whisper large-v3 plus conditional Qwen was selected for the **optional dedicated GPU setup**, and both the keep-Whisper and Qwen-fallback routes ran on Colab GPU audio. This closure records an experimental service path and its measured limitations. It does not certify transcript/translation accuracy on consultations or complete a hosted service; those remain validation and deployment gates before doctor use.

**Decision for the optional self-hosted prototype:** use `faster-whisper` with Whisper **large-v3**, default source-language hint **`ur`**, for the original transcript and direct English translation. Inspect the direct translation. If it is empty, contains source script, or a Qwen language check judges any Latin-text chunk non-English or uncertain, use **Qwen3-4B-Instruct-2507** to translate Whisper's **original transcript**. Preserve both translation candidates and the route decision. The operator can force Qwen for comparison. This is a chosen experiment path, not a measured claim that it will handle every consultation.

[pipeline_colab.ipynb](notebooks/pipeline_colab.ipynb) implements this in one manually started GPU session. It uses sequential model loading so Whisper and Qwen do not need to occupy GPU memory together. It records model names, GPU, timings, approximate sampled GPU memory high points, language-check labels, source text, and both translation candidates in JSON, plus separate text files. One-second GPU sampling can miss brief peaks. Direct audio is limited to 25 MB and 3600 seconds. `ur` is an input hint, including for Punjabi tests; it does **not** guarantee correct Pakistani Punjabi recognition or Shahmukhi output. The combined notebook is independent of the current app importer.

The language check is a conservative routing aid. Latin letters cannot by themselves distinguish English from Roman Punjabi. Qwen's judgment may still be wrong; English-looking output can have incorrect meaning. If Whisper misses words, Qwen cannot reliably recover them from the transcript. Every final candidate needs review against the audio. The two real runs below establish functional routing and preliminary resource measurements, not semantic or clinical accuracy.

### First live combined-notebook run (user-provided JSON)

`punjabi_rec4.mpeg`, 4.428 seconds, on a Tesla T4 with `ur` as the Whisper hint. Whisper's original text was `اسنار شرنوں سوکھ ہو گئی`; its direct English candidate was “With this, Sharan was satisfied.” Qwen's language check returned `ENGLISH`, so the selected translation was Whisper's candidate and **Qwen translation was not invoked**. The English label establishes only that the output looks like English. The audio and a human reference were not provided with this JSON, so transcript accuracy and translation meaning cannot be judged from it.

| Measurement | Reported value |
| --- | ---: |
| Whisper model load | 39.204 s |
| Whisper original transcription | 1.452 s |
| Whisper direct translation | 0.610 s |
| Whisper cell total | 41.423 s |
| Qwen load for language check | 277.506 s |
| Qwen check, no fallback translation | 1.271 s |
| Observed Whisper / Qwen GPU memory high points | 3,479 / 8,001 MiB |

These are one-second samples of device memory and can miss short peaks or include other GPU use. The large Qwen load time makes startup/download and warm-repeat latency important measurements. This run proves that the sequential pipeline can execute on a T4 for a short clip; it does **not** establish a minimum server VRAM, long-recording throughput, fallback quality, or clinical accuracy.

### Pasoori fallback run (user-provided JSON)

`pasoori.mpeg`, 209.304 seconds, on a Tesla T4 with Whisper hint `ur`. Whisper produced an Urdu-script original transcript, but most of its purported English translation was Romanized Punjabi. Qwen labelled **both language-check chunks `NON_ENGLISH`**, so the routing condition correctly invoked Qwen on the original transcript. The Qwen result is English text, but it contains implausible wording, including “I am not a cancerous heart.” The original ASR text also contains apparent recognition errors. Without a reviewed reference aligned to the audio, exact translation accuracy cannot be scored; the English output must **not** be treated as a validated meaning translation. This is a song stress test, not evidence of doctor-conversation quality.

| Measurement | Reported value |
| --- | ---: |
| Whisper model load | 13.232 s |
| Whisper original transcription | 47.657 s |
| Whisper direct translation | 36.670 s |
| Whisper cell total | 99.430 s |
| Qwen load | 33.522 s |
| Qwen language check and fallback translation | 18.129 s |
| Observed Whisper / Qwen GPU memory high points | 12,617 / 8,241 MiB |

The combined measured cells total about **151 seconds**, including model loading, for 209 seconds of audio. The Whisper memory sample is substantially higher than for the 4.4-second clip; investigate longer recordings before selecting VRAM. Qwen split the source text into two chunks, with one boundary inside a phrase, which can reduce context. The run demonstrates correct fallback **triggering**, while the fallback's **meaning quality remains inadequate or at least unverified** on this example.

## 11. Optional personal/dedicated GPU service options

This is a **separate offered setup/service**, not the default app backend. Depending on the customer hardware, the open models could run on an approved GPU workstation at the clinic or on a dedicated GPU server reached through an authenticated HTTPS service. The Colab notebook is an experiment, not an installer or hosted service. Audio handling, consent, retention, access control, and clinical review requirements must be designed before using real consultations.

| Candidate | Fit for this project | Current state |
| --- | --- | --- |
| [Runpod Pods](https://www.runpod.io/product/cloud-gpus) | Dedicated GPU environment and persistent storage; practical first paid pilot for our own container/service. [Serverless](https://www.runpod.io/product/serverless) is an alternative for bursty jobs after packaging is proven. | Research only; no account, payment, deployment, or benchmark verified here. |
| [Lambda Cloud on-demand instances](https://docs.lambda.ai/public-cloud/on-demand/) | GPU VM with direct control over the serving process; compare availability and total running cost. | Research only. |
| [Google Cloud G2](https://docs.cloud.google.com/compute/docs/gpus/create-gpu-vm-g-series) | NVIDIA L4 GPU VM and standard cloud networking/identity options. | Research only; quota and billing need checking. |
| [AWS EC2 G6/G6e](https://docs.aws.amazon.com/ec2/latest/instancetypes/ac.html) | L4/L40S GPU instances and standard cloud deployment controls. | Research only; quota and billing need checking. |
| University GPU server | Potential lower-cost long-term host if administrators permit an external authenticated service. | Access, GPU specification, uptime, and network permission unknown. |

The sequential notebook completed both a short clip and a 209-second song on a [16 GB Tesla T4](https://www.nvidia.com/content/dam/en-zz/Solutions/Data-Center/tesla-t4/t4-tensor-core-datasheet.pdf); observed Whisper device memory reached **12,617 MiB** on the longer recording. A **24 GB GPU** remains a candidate for a paid service with more headroom; compare **48 GB** if concurrent jobs, keeping both models loaded, or latency require it. These are sizing hypotheses, not proven requirements. Record peak VRAM, cold and warm model loading, per-minute-audio processing time, Qwen fallback rate, storage, and total cost per consultation. Prices and capacity vary by region and time; use providers' live quotes at purchase. Modal was explored earlier but not deployed because its payment-method requirement was rejected; Colab remains a manual research environment rather than the planned doctor-facing service.

## 12. Immediate next steps

1. Test the working Gemini workflow on permitted, representative doctor-conversation samples and compare Urdu, Punjabi, and English results against human-reviewed references. Keep model-generated translations as drafts.
2. Record upload time, queue wait, each model's response time/status, fallback count, and total time separately. Use enough samples to estimate normal and slow-case latency; the three timings above are preliminary only.
3. Meet the doctor to confirm transcript layout, language presentation, timestamps, speaker labels, corrections, sign-off, and export format. The current app intentionally does not invent timestamps or speakers.
4. Harden the prototype before any real patient use: user/clinic authentication, authorization, secure deployment and storage, retention/deletion policy, consent workflow, audit trail, and safe backup/recovery.
5. Exercise offline behavior on target phones/computers, including loss of connectivity during capture/upload, browser close/reopen, duplicate sync, and storage limits. Keep the local copy until the server confirms receipt under the agreed policy.
6. Decide the main production provider after comparing Gemini with the existing `gpt-4o-transcribe` adapter on the same reviewed samples for quality, latency, rate limits, cost, and data-handling terms. Add translation/timing stages based on the doctor's confirmed format.
7. When university or paid GPU access is confirmed, package and benchmark Whisper/Qwen as the **optional personal/dedicated installation service**. Investigate long-recording memory use before sizing hardware.

## Key files and references

| File | Purpose |
| --- | --- |
| [manual_colab.ipynb](notebooks/manual_colab.ipynb) | large-v3 transcription, baseline translation, prompted comparison |
| [translynx_colab.ipynb](notebooks/translynx_colab.ipynb) | Separate Shahmukhi ASR experiment |
| [text_translation_colab.ipynb](notebooks/text_translation_colab.ipynb) | Qwen text-to-English translation experiment |
| [seamless_colab.ipynb](notebooks/seamless_colab.ipynb) | Separate SeamlessM4T v2 original-text and English-translation experiment |
| [pipeline_colab.ipynb](notebooks/pipeline_colab.ipynb) | Selected Whisper large-v3 plus conditional Qwen experiment; default Whisper language `ur` |
| `backend/translation_gate.py` | Conservative language routing helpers embedded in the combined notebook |
| `backend/gpu_probe.py` | Approximate GPU memory sampling during the combined experiment |
| [whisper-colab.md](docs/whisper-colab.md) | Earlier manual notebook setup notes; newer settings above take precedence |
| [component-1-current.md](docs/component-1-current.md) | Earlier completion checklist; latest Qwen/TransLynx feedback is recorded in this summary |
| `backend/build_*notebook.py` | Rebuild notebook artifacts from their maintained source |
| `backend/whisper_service/` | Portable Whisper engine and service |
| `backend/main_app/` | Local FastAPI app API, Gemini adapter, job processing and review endpoints |
| `backend/run_main_app.py` | Local Gemini app API launcher; reads the API key with a hidden prompt when run with `--gemini` |
| `frontend/` | React/TypeScript doctor workspace, IndexedDB offline queue, and service worker |
| `data/main_app/` | Local SQLite job records and uploaded audio (not for source control) |
| `backend/tests/` | Local behavior and notebook checks |
| [implementation/README.md](implementation/README.md) | Agreed target workflow and build plan; some prototype status described here has since changed |

Model references: [Whisper](https://github.com/openai/whisper), [TransLynx](https://huggingface.co/Ghost3454/translynx-pakistani-punjabi-whisper-small), [Qwen3-4B-Instruct](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507), [SeamlessM4T v2 Large](https://huggingface.co/facebook/seamless-m4t-v2-large).
