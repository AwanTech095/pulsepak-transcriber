# API transcriber: Deliverable 1 requirements and implementation gaps

Reviewed: 16 October 2026. Source: `F26-127.pdf`, 113 PDF pages, in the parent
workspace folder. Code baseline: `main`, commit `3cb7f69`.

References use **printed report pages**, with physical PDF pages in parentheses.
For example, report p. 39 is PDF page 53. This document separates report commitments
from implementation proposals; it does not change the report or claim completion.

## 1. Feature boundary

### Current milestone clarified by the user — 16 October 2026

Latest scope correction, 18 October: diarization/timestamps/alignment have been
withdrawn from the current prototype after a fresh output missed speaker turns.
These capabilities are deferred, not complete. Active backend: whole-source
gpt-4o-transcribe plus gpt-4.1-mini English; review/approval/export work is next.
See [backend completion plan](backend-completion-plan.md). The following update
describes the earlier provider plan and is historical.

Earlier update, 18 October: the standalone prototype now selects gpt-4o-transcribe,
gpt-4.1-mini translation/exact-text assignment, and gpt-4o-transcribe-diarize
speaker intervals. One corrected-timing alignment sample passed user review;
main-app integration and report acceptance checks remain open. See
[the current scope/checklist](api-transcriber-final-scope.md) and
[the OpenAI research note](openai-transcriber-research.md). References to Gemini
below describe the existing code baseline, not the user's intended final provider.

Finish the **standalone API transcriber**, independently of components not yet
started. The integrated architecture and requirement mapping below remain future
integration context, not prerequisites for this milestone. This clarification
supersedes the earlier recommendation to start with encounter/access integration.

Use local recording/transcript UUIDs; do not require a FHIR patient or encounter
to record, process, review, approve locally or export. Preserve an integration
boundary for later linking without implementing placeholder clinical records.

Standalone functionality to complete and verify:

- Microphone capture with start/stop and proposed pause/resume, visible duration,
  language selection, recording-consent acknowledgement and supported-file upload.
- Original-language transcription and English translation where available; clear
  mixed-language/unclear-output and translation-unavailable handling.
- Persistent recording/job records, visible processing/error states, duplicate-safe
  upload and controlled retries, with measured latency and restart recovery.
- Audio playback, a transcript review queue, editable source/translation, saved
  revision history and exact-version local approval invalidated by subsequent edits.
  Until shared identity exists, do not describe that approval as an authenticated
  clinician sign-off or clinical publication.
- Reliable completed-recording device queue and reconnect/manual sync, with
  interrupted capture/upload and browser-reopen behavior tested and documented.
- Export of reviewed text, local recording management and an explicit standalone
  retention/deletion policy. Do not wait for nonexistent FHIR publication before
  defining local retention; never delete unfinished review work unexpectedly.
- Representative Urdu/Punjabi/English/mixed-speech quality tests and measurable
  performance. Evaluate existing speaker guesses separately; verified diarization
  and exact timestamps are not established capabilities.

Live contextual prompts are independently buildable in principle without FHIR:
use incremental text and advisor-approved questions, without patient history for
now. Their provider/incremental method still needs a feasibility test. They remain
a separate planned phase; do not silently remove the report commitment or block
completion of the completed-recording milestone on it.

Defer patient registration/encounters, FHIR/HAPI, clinical extraction and mapping,
clinical publication/provenance, patient portals, reminders/analytics, shared
Keycloak/facility/assignment integration and the Android client. Provider keys stay
on the backend. Safe public or multi-user deployment remains a separate milestone;
the existing unauthenticated local app must not be presented as one.

PostgreSQL and a separate worker remain the integrated report design. Assess their
timing against standalone persistence/recovery needs; migration alone is not a
prerequisite for local functional evaluation. Local web offline tests do not close
the later Android acceptance requirement.

For the acceptance table below, AT-02–AT-07 and AT-09–AT-14 contain standalone
subchecks to adapt to local UUIDs and local approval. Record their actual evidence;
do not mark identity, Android or downstream integration portions passed. AT-01,
AT-08 and the shared-system portions remain deferred; AT-15 is a separate hosting
milestone, and AT-16 is the separate planned live-prompt phase.

The transcriber delivers an encounter-linked, clinician-reviewed, versioned source
transcript, with English translation where available, to the next processing stage.
It must not turn one transcript approval into approval of extracted clinical facts
or publication to the patient record. The report explicitly separates these two
approval stages. Sources: sections 4.1, 5.3, 5.5 and 6.4.3; pp. 37, 73, 89
(PDF 51, 87, 103).

**Completed-recording feature flow required by the report:**

1. Authenticate the actor and authorize their facility/patient/encounter access.
2. Confirm the patient and encounter; obtain recording consent before capture.
3. Record or upload supported audio; associate it with the encounter and protect
   temporary files outside SQL storage.
4. Persist a transcription job; a separate worker invokes a replaceable provider.
5. Show processing status and actionable failures; allow bounded, authorized retry
   without creating another transcript or encounter.
6. Show editable original text, translation where produced, and permitted temporary
   playback in the clinician's review queue.
7. Save each text change as a new content version. Record who approves exactly
   which version; changed approved content requires renewed approval.
8. Make only the approved source version eligible for extraction. Subsequent source
   changes invalidate affected downstream work; stale approvals cannot authorize it.
9. Remove audio according to the agreed review/save/retention conditions; track and
   retry cleanup failures. Transcript approval alone is not proof that downstream
   clinical saving succeeded.

The report also commits to **live contextual prompts** (FR-D05 / UC-04), requiring
incremental transcription. The current completed-recording path can be finalized
as one milestone, but cannot be presented as completion of live prompts. The
report repeatedly identifies the live method/provider as pending rather than
already implemented. Sources: pp. 39, 49, 73, 85 (PDF 53, 63, 87, 99).

## 2. Functional requirement traceability

Statuses describe current source code, not verified clinical behavior.

| Requirement and report reference | Transcriber obligation | Current state / gap |
| --- | --- | --- |
| FR-D04, p. 39 (PDF 53); UC-03, p. 48 (PDF 62) | Record/upload for selected encounter; status and retry | Partial: capture, validation, status and manual retry exist; no patient/encounter linkage, identity checks or consent workflow |
| FR-D06, p. 39; UC-05, p. 49 (PDF 63) | Edit source/translation and approve a specific version | Partial: corrected text and approval timestamp exist; no immutable text history, content/reviewed version or authenticated reviewer |
| FR-D13, p. 39 | List transcripts awaiting review | Partial: generic job list exists; no dedicated permission-scoped review queue with version context |
| FR-S03, p. 40 (PDF 54) | Permit staff capture where authorized | Missing: server cannot distinguish staff from clinicians; staff must not approve transcripts |
| FR-D01 / FR-X01, pp. 39, 41 (PDF 53, 55) | Valid identity and scoped access on every protected operation | Missing: all jobs, audio, review and exports are currently unauthenticated |
| FR-D02 / FR-D03, p. 39; UC-02, p. 48 | Select confirmed patient and start encounter | Shared-system dependency: transcriber consumes validated encounter context; do not invent a disconnected patient database |
| FR-X02, p. 41 | Persistent job states and retries | Partial: job metadata is persisted; executor is in the API process, job/transcript lifecycles are conflated and attempts are not persisted per execution |
| FR-X09, p. 42 (PDF 56) | Temporary audio cleanup after required review/saving | Missing server retention scheduler/policy/state; current consultation files are retained |
| FR-H04 / FR-H06, p. 40; UC-07, p. 50 (PDF 64) | Android queued audio and explicit sync/conflict states | Integration contract needed: browser IndexedDB queue is useful prototype work, not fulfillment of the Kotlin/OHS Android requirement |
| FR-P07, p. 41 | Optional permitted patient access to own reviewed transcript | Later integration: never expose drafts; shared publication/access gates still apply |
| FR-D05, p. 39; UC-04, p. 49 | Incremental text feeding approved contextual questions | Not implemented; keep an explicit separate planned milestone |
| FR-D07 / FR-X03, pp. 39, 41; sections 5.5–5.6 | Extraction receives approved source version | Downstream boundary: transcriber must expose/enforce approved-version eligibility, not generate structured facts during transcription |

FR-D08/D09 and FR-X04–X07 concern clinical approval, FHIR validation, publication,
provenance and patient visibility. These belong to downstream modules. They still
constrain invalidation, access and cleanup integration. TXT download is not FHIR
publication and must not be labelled as successful clinical publication.

## 3. Non-functional requirements that apply

| Report requirement | What completion means for this service | Current gap |
| --- | --- | --- |
| NFR-01, p. 44 (PDF 58) | Keycloak-issued identity checked by FastAPI; role plus facility/assignment/ownership checks; HTTPS; private data services; server-only keys | Keys are backend-only, but no user token validation, scoped ownership or HTTPS deployment |
| NFR-02, p. 44 | Exact-version approval; edits require approval again; clinical approval/publication remain separate | Existing boolean review endpoint can save changed text with `approved=true`; no stale-version protection or downstream invalidation |
| NFR-03, p. 44 | Protected audio outside SQL; agreed successful/abandoned/failed-work retention; fictional development records until permissions and provider handling approved | Files are outside SQLite, but no cleanup policy/job/secure pilot storage evidence |
| NFR-04, p. 44 | Duplicate-safe retries/sync; visible failures; persistent storage, backups and recovery | UUID/hash checks and restart-to-failed behavior exist; concurrent writes, durable worker claims and backup restore need work/testing |
| NFR-05, p. 45 (PDF 59) | Queued Android audio survives offline use, status/conflicts visible on target devices | Web queue is partial supporting work; no Android implementation or end-to-end contract evidence |
| NFR-06, p. 45 | Responsive portal while background work runs; current statuses; measured latency and facility-scale capacity | In-process worker and polling exist; no measured pilot load, queue/per-attempt breakdown or agreed performance thresholds |
| NFR-07, p. 45 | Role-specific actions; usable review and clinically reviewed translated wording where patient-facing | Basic UI exists; role restrictions and medical-advisor usability evaluation missing |
| NFR-08, p. 45 | FHIR R4 4.0.1 for published clinical resources | Interface constraint: approved transcript is application working data; downstream mapper handles FHIR, not the speech provider |
| NFR-09, pp. 45–46 (PDF 59–60) | Modular provider interface, separate worker, documented native service deployment and repeatable setup on another machine | Concrete Gemini adapter exists; generalized interface/configuration, independent worker and verified deployment remain incomplete |

Do not invent numerical requirements. The report leaves quality metrics, sample
counts, performance deadlines and acceptance thresholds to later provider selection
and clinical evaluation (sections 4.4.6, 5.13; pp. 45, 78).

## 4. High-level architecture to preserve

Sources: sections 4.7.2, 6.3–6.4, Table 6.1; pp. 53–54, 82–89, 91
(PDF 67–68, 96–103, 105).

| Component | Report design | Implication for transcriber |
| --- | --- | --- |
| Doctor/staff client | React + TypeScript | Keep existing UI, add encounter context and scoped review workflow |
| Mobile capture | One Kotlin/Compose application, health-worker view, OHS building blocks | Define authenticated audio-upload/status interfaces usable by mobile; do not substitute the web PWA for Android |
| Identity | Keycloak OpenID Connect | Validate tokens and implement application permissions in FastAPI |
| Application API | Modular Python/FastAPI backend | Audio intake, access, versioned review, job/status and provider orchestration |
| Background work | Separate Python worker, persisted jobs | Replace API-process executor with an independent worker; a new broker/microservice per feature is not mandated |
| Workflow persistence | PostgreSQL application storage | Migrate SQLite prototype job/review data into report-aligned entities and migrations |
| Clinical storage | HAPI FHIR JPA, separate clinical database | Validate patient/encounter references through the clinical service; never edit HAPI database tables directly |
| Audio storage | Protected temporary files outside SQL | Persist references/state, not audio blobs, in workflow tables |
| Speech inference | Replaceable provider, API or local candidate | Keep selected API credentials/model/address in configuration; do not hardcode Gemini into the domain contract |
| Operations | Native services, HTTPS entry, private databases, persistent storage and backups | Choose compatible hosting/OS/reverse proxy after evaluation and verify startup/recovery on another machine |

Gemini and the local Whisper branch are candidates; the report does not select a
final production model. A commercial "doctor box" is our separate development
direction from prior discussion, not an already confirmed deployment promise in
Deliverable 1. Reliable diarization is explicitly not assumed (section 6.2.2, p. 80).

### Figures and interface designs inspected

- Figure 6.1, p. 83 (PDF 97), shows the FastAPI/worker boundary, private stores,
  temporary files and speech-provider path. Its provisional Keycloak labels are
  clarified by Table 6.1 and the surrounding text, which select Keycloak.
- Figure 6.2, p. 86 (PDF 100), explicitly places `approveTranscript(version)`
  before extraction, and `approveDraft(version)` before FHIR publication. It
  distinguishes a queued job ID, result retrieval and publication reconciliation.
- Figure 6.3, p. 88 (PDF 102), shows native worker/API/Java/database services,
  protected temporary audio and the HTTPS public entry. AnyDesk is administration.
- Figure 6.5, p. 93 (PDF 107), identifies `AccessService.authorizeAccess`,
  `ConsultationService.submitRecording/approveTranscript`, and the
  `TranscriptionProvider.transcribe` interface. These are domain responsibilities,
  not a requirement to deploy each class as an independent microservice.
- Figure 4.11, p. 62 (PDF 76), agrees with the transcription/job field tables and
  represents patient/encounter references as FHIR links rather than SQL-owned
  clinical entities.
- Figures 4.5–4.7, pp. 58–59 (PDF 72–73), illustrate patient context, recording
  timer/pause/stop, languages, consent, a prompt panel, separate transcript/draft
  queue items, approval version/reviewer details, audio playback and source evidence.
  The illustrated transcript also has timestamps and speaker labels. These are
  design intent needing feasibility/format clarification: exact timing granularity
  is unspecified and reliable diarization is expressly not assumed. Preserve the
  intended evidence navigation, but never populate invented timing or identities.

The figure showing a clinical draft beside its source represents the downstream
clinical-review stage. It does not permit extraction from an unapproved transcript
or merging the two approvals. Figure 4.6 explicitly shows an approved source version.

## 5. Low-level data and state requirements

**Direct report fields:** Tables 4.19 and 4.21, pp. 66–67 (PDF 80–81).

| Entity | Fields relevant here |
| --- | --- |
| Transcription | `transcription_id`, `created_by`, optional `reviewed_by`, required `encounter_ref`, `language`, `transcript_text`, optional `translation_text`, `content_version`, optional `reviewed_version`, `audio_status`, `status` |
| Processing job | `job_id`, `transcription_id`, optional `clinical_draft_id`, `job_type`, `status`, `attempts`, optional `last_error`, `created_at`, `updated_at` |
| Downstream clinical draft | `transcription_id`, `source_transcript_version`, its own draft/review/publication versions and states |

The report also requires history and audit mechanisms but deliberately does not
fully specify their tables (p. 64, PDF 78; section 6.6.5, p. 94, PDF 108).
Adding only counters will not preserve earlier text or establish who approved it.

**Implementation proposals to agree before coding:**

- Separate recording/transcription identity, job execution state and transcript
  review state. Persist jobs as `queued`, `running`, `succeeded`, `failed`, using
  Table 4.21 terminology. Section 6.6.2 also uses `completed`; choose and document
  one canonical name and map UI labels consistently.
- Add immutable transcript revision snapshots and approval/audit records. Use
  expected-version checks on save/approve to refuse stale concurrent requests.
  Treat editing and approval as separate actions so changed approved content goes
  back to review before an explicit renewed approval.
- Retry a failed job against the same transcription; retain distinct execution
  attempts/provider attempts and safe diagnostic metadata. Reconcile interrupted
  work without blindly issuing another possibly billed provider request.
- Keep provider raw output distinct from reviewed revisions. Define translation
  as optional with a visible availability/error state instead of inventing text.
  Current normalization requires an English string; change deliberately if this
  prevents a valid source-only result from being reviewed.
- Record consent context and validated patient/encounter/facility linkage. A checkbox
  and a client-supplied ID alone cannot prove scope authorization.
- Add audio file references, retention eligibility, deletion status/failures and
  cleanup retries. Final retention durations and durable-save signals require a
  clinical-policy decision; do not delete on transcript approval alone.
- Expose a stable approved-source interface to extraction, including exact version.
  Define the invalidation event/contract now, even if extraction is built separately.
  Existing published clinical records must follow the agreed amendment workflow;
  transcript edits must not silently rewrite previously published care instructions.

These proposals supplement the report; endpoint paths, table implementation,
consent fields and event names are not prescribed in it.

## 6. Acceptance checklist and evidence

Each item is pending implementation or verification unless explicitly marked.
The earlier 67 passing backend checks and frontend build are prototype evidence,
not certification of these acceptance conditions.

| Check | Requirement / source | Required evidence |
| --- | --- | --- |
| AT-01 Authorized capture | FR-D04/S03/X01; UC-03 | Valid scoped encounter succeeds; missing/invalid token and foreign facility/patient/encounter are refused |
| AT-02 Input/consent handling | UC-03; section 6.6.1 | Consent prerequisite enforced as agreed; empty/corrupt/unsupported/oversized/overduration audio rejected without orphaned data |
| AT-03 Idempotent submission | FR-X02; NFR-04 | Retrying the same submission, including after a lost acknowledgement and under concurrent requests, creates one transcript and encounter linkage |
| AT-04 Persistent worker | FR-X02; NFR-06/09 | Separate worker consumes durable jobs; API remains responsive; service restart leaves no permanent running state or duplicate execution |
| AT-05 Failure/retry | UC-03; section 6.6.2 | Controlled error/status retained; bounded retry on same transcript; unknown provider completion is explicit |
| AT-06 Versioned correction | FR-D06; UC-05; section 5.5 | Save creates new revision; original and previous text recoverable; stale save is rejected |
| AT-07 Exact approval | NFR-02; section 6.4.3 | Only clinician approves current version; reviewer/version/time persisted; subsequent edit requires renewed approval |
| AT-08 Extraction boundary | UC-05; sections 5.5–5.6 | Unapproved/stale source rejected; approved snapshot/version accepted; dependent stale extraction/approval invalidated |
| AT-09 Scoped review queue | FR-D13; NFR-01 | Only permitted awaiting-review transcripts shown; staff capture rights do not grant approval |
| AT-10 Review/playback | UC-05; NFR-07 | Original/optional translation, revisions and audio visible as permitted; deletion yields clear playback-unavailable state; advisor feedback recorded |
| AT-11 Audio lifecycle | FR-X09; NFR-03; section 6.6.4 | Successful workflow cleanup and failed/abandoned expiry obey agreed policy; failure recorded/retried; no premature loss |
| AT-12 Mobile upload boundary | FR-H04/H06; UC-07 | Android-client or contract-level tests cover stable submission IDs, pending/receipt states, conflicts and interrupted upload; final requirement tested on Android |
| AT-13 Quality evaluation | Sections 5.13, 6.6.6 | Permitted Urdu/Punjabi/English and mixed recordings with human references; clinically important omissions, negation/medicine/number errors, noise/overlap and translation meaning reviewed |
| AT-14 Latency/capacity | NFR-06; section 6.6.6 | Measured upload, queue, provider attempts/backoff and overall time; chosen facility workload; thresholds agreed after provider evaluation |
| AT-15 Deployment/recovery | NFR-01/04/09; section 6.6.7 | Fresh-machine native setup, HTTPS, private stores, server-only secrets, restart recovery and tested backup restore |
| AT-16 Live prompt milestone | FR-D05; UC-04; section 5.4 | Incremental source feeds advisor-approved questions with rule validation/deduplication; answered/dismissed/not-applicable state; unavailable state and checklist fallback where available; no diagnosis/prescribing |

Section 5.13 leaves exact sample size/metrics/thresholds open. WER/CER and a
clinically significant error checklist are proposed evaluation tools, not numerical
commitments already present in the report. Current 25 MB / 3600-second limits are
prototype configuration; section 6.6.1 says final limits are established by testing.

## 7. Build order and proposed two-person ownership

| Phase | Developer A / user (proposed) | Developer B / partner (proposed) | Shared completion gate |
| --- | --- | --- | --- |
| 1. Agree contract | Define transcription, job, revision and provider contracts; PostgreSQL migrations | Define encounter-aware capture, review queue and versioned editing UI against fixtures | Status names, optional translation, errors, ownership, approval and mobile upload contract agreed |
| 2. Identity and persistence | Keycloak token/access integration; scoped APIs; immutable revisions and reviewer approvals | Role-appropriate views, capture context and consent UI; conflict/stale-version handling | Cross-user access refused; edits invalidate approval; both clients use same schema |
| 3. Worker and recovery | Separate persisted worker; provider config, attempt/timing records, retry/recovery and cleanup | Status/retry/review UX, temporary playback states and queued-upload recovery | AT-01–AT-12 exercised at service level; remaining Android integration explicitly tracked |
| 4. Evaluation and deployment | Reproducible native service startup, persistent stores, backups and API load checks | Browser/device workflow checks, advisor feedback and report/review usability | Agreed quality/latency criteria met on shared reference set; restart/restore demonstrated |
| 5. Planned live prompts | Incremental provider/prompt contracts and approved-question rules | Prompt panel, response states, unavailable/checklist behavior | AT-16 separately demonstrated; never silently omitted from full report scope |

This replaces the earlier generic backend/frontend split with report-specific tasks.
Names and task branches are still proposals. Patient registration/FHIR encounter,
Keycloak and downstream publication may be delivered by shared platform work;
use explicit integration interfaces and fixture tests until those services exist.
Fixtures let development proceed but do not close the real integration acceptance gate.

**Proposed immediate next development task:** approve the service data/API contract
and implement persisted transcript revisions with exact-version approval, alongside
encounter/access integration. This is a foundation for the report's next extraction
stage. Preserve the current prototype for regression comparison rather than tuning
provider prompts before its workflow contract is settled.

## 8. What the report does not require us to claim

- No fixed Gemini/Whisper model, guaranteed speaker identities or guaranteed
  Shahmukhi output is selected by the specification.
- The review mockup illustrates timestamps/speaker labels, but no exact timing
  granularity or reliability guarantee is specified. Resolve that design detail;
  do not silently drop it or promise verified diarization. PDF/DOCX export templates,
  numerical WER targets and fixed turnaround deadlines are not specified.
- No offline inference on Android is promised. Queued capture and online processing
  are separate states, even when the server uses locally hosted inference.
- No model training is required by the baseline evaluation plan (section 5.13).
  Fine-tuning remains a separate possible experiment from earlier discussions.
- No automatic diagnosis, prescribing, patient-facing unreviewed drafts or direct
  LLM-to-FHIR publication belongs in the transcriber.

## 9. Decisions still required

1. Pilot inference provider/model after representative quality, latency, cost and
   privacy evaluation; current adapter names are configuration, not verified availability.
2. Recording-consent and retention policy, including failed/abandoned work, device
   copies, provider-hosted copies and cleanup failure recovery.
3. Clinical approval/revision audit design and downstream invalidation interface.
4. Patient/encounter and identity integration owners and fixture-to-live rollout.
5. Translation presentation, advisor-approved review layout and any additional exports.
6. Reference-set size, quality criteria, capacity and performance thresholds.
7. Incremental transcription approach for the separate live-prompt milestone.
8. Native hosting OS, HTTPS entry, service startup and backup/restore arrangement.

## Source map

- Feature/role requirements: sections 4.1–4.2, pp. 36–42 (PDF 50–56).
- Quality/NFRs/assumptions: sections 4.3–4.5, pp. 42–47 (PDF 56–61).
- Capture/review/mobile use cases: UC-03–UC-07, pp. 48–50 (PDF 62–64).
- Stack/screens: sections 4.7–4.8, pp. 53–60 (PDF 67–74).
- Data/versioning: section 4.9, pp. 61–67 (PDF 75–81), especially pp. 64, 66–67.
- Risks: section 4.10, pp. 69–70 (PDF 83–84).
- Capture/prompts/review/extraction: sections 5.2–5.6, pp. 72–74 (PDF 86–88).
- Synchronization/evaluation: sections 5.11–5.13, pp. 76–78 (PDF 90–92).
- Architecture/worker/providers: sections 6.2–6.5, pp. 80–93 (PDF 94–107).
- Recovery/versioning/audio/audit/testing/deployment: section 6.6, pp. 93–95
  (PDF 107–109).

Code inspected: `backend/main_app/app.py`, `backend/main_app/gemini.py`,
`backend/transcriber/store.py`, `frontend/src/App.tsx`, `frontend/src/api.ts`,
`frontend/src/offline.ts`, `frontend/src/main.tsx`, and `frontend/public/sw.js`.
