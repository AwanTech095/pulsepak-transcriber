# Backend contract for the frontend phase

Current text-only local prototype, 18 October 2026. The user will supply frontend
requirements next. No frontend source changes in the reliability milestone.
Live schema: http://127.0.0.1:8001/docs after starting the backend.

| Endpoint | Frontend use |
| --- | --- |
| GET /api/config | Configured flag, actual model/translation_model, limits, retention, execution mode and storage warnings; no API key |
| POST /api/recordings/{uuid}?filename=...&language=ur | Upload raw audio bytes; language may be ur/pa/en or omitted for auto; keep same UUID/bytes for sync retry |
| GET /api/jobs | Persisted jobs/status, review versions and audio_available |
| GET /api/jobs/{uuid} | Latest job, stages, processing attempts, saved text and review state |
| POST /api/jobs/{uuid}/process | Explicit processing retry for failed/awaiting-provider job; never retry automatically after timeout |
| GET /api/jobs/{uuid}/audio | Playback if available; missing audio does not remove completed text |
| PUT /api/jobs/{uuid}/review | Save source/English with loaded base_version; changed text creates revision |
| POST /api/jobs/{uuid}/approve | Approve current saved revision using revision and base_version |
| GET /api/jobs/{uuid}/revisions | Saved source/English revisions and approval/invalidation events |
| GET /api/jobs/{uuid}/export.txt or export.html | Select revision and loaded base_version; status/version-aware file download |
| DELETE /api/jobs/{uuid} | Confirmed server audio/job/history removal with confirm:true and loaded base_version where available |

Review PUT body:

```json
{"base_version": 1, "original_text": "Reviewed source", "english_text": "Reviewed English"}
```

Approval POST body (use returned numbers, not these fixed examples):

```json
{"base_version": 2, "revision": 2}
```

Save first, then approve. Unsaved browser edits must not silently export or receive
approval. Keep the version loaded with editor text, rather than replacing it with
background-polled metadata. 409 means compare/reload before saving again. Changing
approved text clears current approval; history remains. Editing source does not
automatically retranslate English. Do not show paragraphs as verified speakers.

Main states: awaiting_provider, queued, processing, failed, needs_review, approved.
Deletion adds deleting and cleanup_failed. Completed result is a draft until
reviewed. Processing stage plus attempts identify failures; successful earlier
stages can be reused during explicit retries. Request timeout can be billed even
when no result is received. Poll the existing UUID before considering a retry.

Error handling: 400 interrupted/empty upload; 413 size limit; 415 unsupported
extension; 422 invalid content/parameters; 409 ID/content conflict, stale review
or unavailable operation; 404 missing recording/revision/audio; 410 deleted ID
or playback after deletion request; 503 incomplete local save/cleanup/scheduling.
For deleted-ID upload 410, discard the stale queued copy rather than regenerate
its UUID automatically. A new UUID is reserved for an intentional new upload.

Use source/English controls, saved revision/status, stage/error messages, playback,
revision export and explicit delete confirmation. Model badges should use config;
the redesigned frontend now uses actual config models and omits speaker guesses.
The API retains raw provider evidence for diagnostics; normal clinician-facing
views should focus on the editable transcripts and review state. Keys stay on
the backend. See [readiness evidence](backend-reliability-and-readiness.md).
