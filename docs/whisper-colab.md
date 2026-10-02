# Step 1: Original transcript and English translation on Colab

This step produces both the original-language transcript and English translation with Whisper large-v3 on a Colab GPU. The same loaded model runs two passes: `transcribe`, then `translate`. Turbo is not trained for translation, so the notebook now uses large-v3 with `task="translate"` and `float16` GPU precision. It is heavier/slower than turbo. No local app, API key, Modal account, or paid API is required. App integration is the next step; GPT transcription is deferred.

1. Open Google Colab and use **File → Upload notebook** to upload `notebooks/manual_colab.ipynb` from this project.
2. Choose a GPU under **Runtime → Change runtime type**.
3. Run setup cells **1 and 2** once per session.
4. Run cell **3** and select one permitted public recording, up to **120 seconds / 25 MB**. The comparison defaults to `language = "pa"`, matching the earlier Punjabi test. For other recordings choose the **spoken input** language: `pa`, `ur`, or `en`. Do not set `en` for Urdu audio to force English; the translation task controls the output.
5. Run cell **4**. It downloads/loads Whisper large-v3 on the first run and prints both the original transcript and English translation, with separate timing metadata.
6. Run cell **5** to download a combined JSON, an `.original.txt` file, and an `.english.txt` file. If the browser blocks additional downloads, use Colab's Files panel under `pulsepak_results`.

The current comparison passes the original file to faster-whisper and omits the temperature argument, matching the supplied example. A separate validation decode still checks duration but is not fed to the model. `beam_size=5` and `vad_filter=True` remain enabled. No prompts or Shahmukhi conversion are added. Library versions and audio must also match for a strict reproduction; the earlier environment versions are not known.

After updating from the old notebook, upload the new notebook and restart the Colab session before running all cells. This clears the old turbo model. Downloaded JSON includes separate `transcription` and `translation` objects with their own languages, segments, and timings. The `result` field remains an alias of the English translation for compatibility with the earlier app importer; that importer does not yet display both outputs.

For another recording in the same session, rerun cells **3–5**. The loaded model is reused. If the session disconnects, rerun setup. Save your results before ending the runtime.

The notebook embeds the same engine as `backend/whisper_service/engine.py`; it does not clone the private repository or run a server. Supported input: WAV, MP3, MP4, MPEG, MPGA, M4A, WEBM, OGG, FLAC. Job ZIP input remains available for the later app connection.

## What has and has not been verified

Local tests validate audio decoding, file limits, input/result matching, and the notebook flow with stub inference. A successful real Colab run is still needed to verify GPU dependencies, model loading, and transcription quality. No real inference was performed locally and no paid API calls were made for this step.

If setup or inference fails, share the failing cell's error text. Do not switch to CPU silently; we need to validate the GPU path. An empty transcript can mean no speech was detected. Urdu/Punjabi accuracy, especially medical terminology, still requires evaluation with suitable recordings.

For developers, regenerate the notebook after editing its sources:

```powershell
.\backend\.venv\Scripts\python.exe backend\build_colab_notebook.py
```

The notebook is a manual interactive session, not an automatic app hosting service. See [Colab's FAQ](https://research.google.com/colaboratory/faq.html) for availability and restrictions.
