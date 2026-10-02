# Manual Colab and GPT-4o transcription

This guide describes the **existing local prototype**, including its historical manual Colab workflow. The current product direction uses an API-backed main app, keeps Whisper/Qwen as an optional personal/dedicated GPU service, and adds offline recording with later sync; see [the implementation plan](../implementation/README.md). Modal deployment is not required. The local browser workspace supports audio upload/playback, persistent jobs, transcript import, corrections, text/JSON download, and deletion. Use one app process on localhost. This is not yet a publicly deployed, multi-user doctor application.

## 1. Start the workspace

From the `pulsepak-transcriber` repository root:

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-app.txt
.\backend\.venv\Scripts\python.exe backend\run_app.py
```

Open **http://127.0.0.1:8000**. No environment activation, local GPU, Modal login, OpenAI key, or Node build is required. Stop with Ctrl+C. If the port is occupied, append `--port 8001` and open that port instead.

Use permitted public recordings up to **120 seconds and 25,000,000 bytes**. Supported extensions: WAV, MP3, MP4, MPEG, MPGA, M4A, WEBM, OGG, FLAC. Files are decoded locally to validate audio and duration; Whisper inference runs on Colab. These are short-clip prototype limits; long-audio chunking is not implemented.

## 2. Manual Colab workflow

1. Select **Whisper — manual Colab**, choose audio and a language hint, then **Create Colab job**.
2. From that job, **Download notebook** and **Download job ZIP**.
3. Open [Colab](https://colab.research.google.com/), choose **Upload notebook**, and open the downloaded notebook. This works with a private GitHub repository and unpushed local changes.
4. Choose a GPU runtime. Run setup cells 1–2 once per session.
5. Run cell 3 and select the job ZIP. Run cell 4 to transcribe. The first job downloads/loads `large-v3-turbo`; subsequent jobs reuse it if you rerun only cells 3–5.
6. Run cell 5 to download `<job-id>.result.json`.
7. Return to the matching local job, choose that JSON and **Import result**.
8. Listen, edit, **Save edits**, and download the transcript. Original model output is preserved separately.

The notebook embeds the existing Whisper engine and tested job reader. It does not clone GitHub or need repository credentials. Job ID and audio SHA-256 prevent accidental cross-recording imports; these are consistency checks, not proof of model provenance. The old `whisper_colab.ipynb` is a standalone experiment; use **manual_colab.ipynb** for app jobs.

Nothing runs automatically in Colab. No tunnel, hosted API, external queue worker, keepalive, or Drive mount is used. GPU availability and session lifetime depend on Colab. If a runtime ends, reconnect, rerun setup, and upload the same job ZIP again. Failed imports leave the job awaiting a result. An empty transcript is valid when no speech is detected.

## 3. Enable the OpenAI option later

The backend calls the Audio Transcriptions endpoint with exactly **gpt-4o-transcribe**, multipart audio, and JSON output. Auto language omits the language hint. No translation, speaker labels, or segment timestamps are fabricated. Punjabi/Urdu/mixed-speech quality still needs measurement.

When ready, enable billing/credits and model access in your OpenAI API project and create an API key. You pay for API usage; you do not buy/download the model. A ChatGPT subscription does not configure this app's API access.

Stop the app and restart:

```powershell
.\backend\.venv\Scripts\python.exe backend\run_app.py --openai
```

Enter the key at the hidden terminal prompt. It remains in that process environment, not a file or the browser. Alternatively, supply `OPENAI_API_KEY` in the process environment and use the normal launch command. `.env` files are **not automatically loaded**.

Select **GPT-4o — OpenAI API**, acknowledge paid submission, and submit a recording. The UI shows queued/processing/completed/failed states. One OpenAI job runs at a time. Key presence enables the option; a live request must still validate billing, permissions, and model availability.

Authentication, quota, format, network, and timeout failures are handled without exposing raw provider responses. There are **no automatic retries**, no paid fallback from Colab, and no inference calls on startup. If a request times out or the app stops during processing, it may already have incurred cost; inspect provider usage before manually resubmitting.

## Storage and access

- Audio and SQLite job metadata are in `data/workspace/`, ignored by Git. They survive restarts until you delete them.
- **Delete local recording and result** removes the app's audio and database entry, but not exported files, Colab copies, browser memory, or provider-held data. SQLite deletion is not secure disk erasure.
- The app binds to `127.0.0.1`; a temporary page token guards API requests and cross-origin requests are rejected. It is for one trusted local user, not shared machines or public deployment. Do not expose it with a tunnel or run multiple workers against its database.
- Use public test data until consent, access control, retention, and deployment requirements are implemented.

## Verification and remaining work

```powershell
.\backend\.venv\Scripts\python.exe -m pytest -q backend
```

Tests cover real decoding, export → notebook processor → import (stub inference), wrong-job/tampered data rejection, correction preservation, persistence, restart recovery, and OpenAI multipart/error handling using mock HTTP. They do not spend money, download model weights, or prove model accuracy.

After changing notebook helper code, regenerate the notebook:

```powershell
.\backend\.venv\Scripts\python.exe backend\build_colab_notebook.py
```

Next validation: one real Colab GPU recording, then one paid OpenAI recording when key/billing are ready. Later, add the university Whisper HTTP adapter to this job flow, reusing `backend/whisper_service/`. Confirm university networking and HTTPS/authentication first. React doctor UI, microphone recording, long-audio chunking, and production deployment remain later components.

## Primary references

- [OpenAI Audio API reference](https://developers.openai.com/api/reference/resources/audio)
- [OpenAI file transcription guide](https://developers.openai.com/api/docs/guides/speech-to-text)
- [Colab FAQ and restrictions](https://research.google.com/colaboratory/faq.html)
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
