# Component 1: manual Colab processing and translation

This status supersedes the earlier Modal deployment plan.

The Whisper/Qwen path is now the **optional personal/dedicated GPU service**. The main doctor application will use an API-backed route; see [the implementation plan](../implementation/README.md).

## Status: manual research prototype complete; translation quality unresolved

Component 1 is closed for the manual research/prototype scope. The combined `notebooks/pipeline_colab.ipynb` selected Whisper large-v3 (`ur` default) with conditional Qwen translation. User-provided Colab JSON shows one English Whisper result kept and one Roman Punjabi Pasoori result routed to Qwen. This is functional routing evidence, not evidence of consultation accuracy or a deployed service. See `readmeUpdated.md` for timings, sampled memory, and the next component.

Whisper large-v3 has run on multiple recordings in Colab, confirmed by the user. Some Punjabi translation results still contain Romanized speech. Changing precision and input handling did not consistently resolve this.

The separate TransLynx Shahmukhi notebook was tested by the user and did not work satisfactorily on their recordings. The Qwen3-4B-Instruct text-translation step worked on one submitted transcript, but the combined notebook's Pasoori fallback produced questionable meaning. Neither model has a representative quality score.

## Earlier separate translation experiment

1. Download the combined JSON from `manual_colab.ipynb` or result JSON from `translynx_colab.ipynb`.
2. Open `notebooks/text_translation_colab.ipynb` in a fresh Colab GPU session. Run cells 1–2 to load the text model.
3. Upload that JSON in cell 3 and select the spoken language. Original-transcript TXT also works. This notebook takes text, not audio; it does not automatically launch the ASR notebook.
4. Run cells 4–5 for candidate English TXT and JSON preserving source text, original result, and translation metadata.

Combined Whisper JSON uses `transcription.text`, not the earlier translation. TransLynx JSON uses the original top-level text. The instruction model is asked to translate meaning and preserve numbers/negation without inventing details. This is requested behavior, not a guarantee.

The source is split into bounded chunks without dropping text; chunk boundaries may lose context. Output reaching its token limit is flagged. Script checks cannot distinguish all Roman Punjabi from English, so every output remains `needs_review`. Review the meaning against the audio and a human reference.

The model runs in Colab without a paid API. Start a fresh GPU runtime so large-v3 does not compete for memory. No ASR notebook or app integration is changed by this experiment.

## Evaluation checklist before doctor use

- [x] Run Whisper on Colab and export results (user-confirmed).
- [x] Preserve original transcript separately from translation.
- [x] Implement an independently testable text-translation step.
- [x] Run Qwen on a failed Whisper translation example and inspect the result; the Pasoori output exposed meaning concerns.
- [ ] Compare several permitted spoken Punjabi/Urdu/mixed clips against fluent human references; include short and multi-minute speech. List songs separately.
- [ ] Record recognition errors separately from translation errors, especially names, negation, symptoms, and numbers.
- [ ] Save source/license, model revision, runtime, latency, and accepted limitations; select a processing path based on results.

The checklist above is the broader evaluation needed before doctor use, not a condition for closing the manual research prototype. A fluent-looking translation can still be wrong. Automatic university GPU hosting, app integration, doctor UI, and GPT API setup are later work.

## Sources

- [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507): multilingual instruction model, Apache-2.0 license. The card does not establish accuracy for this project's recordings.
- [TransLynx](https://huggingface.co/Ghost3454/translynx-pakistani-punjabi-whisper-small): Shahmukhi ASR trained on a small controlled dataset. Its reported score is not evidence of conversation accuracy.
