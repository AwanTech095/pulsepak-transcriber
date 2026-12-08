# Local FHIR R4 workflow

## Publish a synthetic clinical draft

The Clinical page can validate and approve a saved synthetic draft and
publish its mapped clinical resources with `Provenance` as a single
FHIR transaction. It stores the result in PulsePak and reconciles the
same resource IDs with HAPI if confirmation was lost.

Use a development HAPI instance with a Patient and Practitioner tagged
with system `urn:pulsepak:development` and code `synthetic`, plus an
Encounter that references that Patient. Set these backend process variables
before starting FastAPI:

```powershell
$env:PULSEPAK_FHIR_URL = 'http://127.0.0.1:8080/fhir'
$env:PULSEPAK_FHIR_SYNTHETIC_PRACTITIONER = '1003'
$env:PULSEPAK_FHIR_SYNTHETIC_PATIENT = '1002'
.\backend\.venv\Scripts\python.exe backend/run_main_app.py
```

The current test instance has synthetic Patient `1002` and Practitioner
`1003`. Start in **Consultations**. Choose **New patient** to register a
synthetic name, or **Returning patient** to look up an existing registration
ID, such as `1002`. PulsePak creates a separate Encounter and links it to
the recording before enabling capture. Save the generated registration ID
for the patient's next visit.

After transcript approval and clinical draft generation, review
the saved draft and click **Approve & publish synthetic draft**.
PulsePak uses the patient and encounter bound to the recording, validates
the mapped resources, approves the exact version and publishes the transaction.
Legacy synthetic recordings without a visit use the configured test patient.
Published resource references are displayed in the panel. If omitted,
`PULSEPAK_FHIR_SYNTHETIC_PATIENT` leaves target selection in the separate
manual review flow.

The configured Practitioner is a development fixture. Authenticated
clinician provenance, patient and encounter selection before recording,
and authenticated Android access are still required for the report workflow.

## Report-wide draft review

On the Clinical page, open **Review FHIR mapping** on a current saved
draft, enter a FHIR patient and encounter, and select **Validate draft**.
The panel shows the mapped resource, source excerpt and per-item
validation feedback before clinical approval. Preview uses FHIR
`$validate` and creates no clinical resources.

The reference is F26-127.pdf, printed pages 49 and 73–75, especially UC-06
and Table 5.1. Explicit reviewed diagnoses or problems map to
`Condition`. Symptoms, exam findings, assessments and measurements map
to `Observation`. Explicit prescriptions produce draft
`MedicationRequest` resources and follow-up instructions produce draft
`CarePlan` resources. Denied symptom wording is preserved with an
explicit denied interpretation. Uncertain items and sections outside the
table are shown with their mapping status. This is a proposal for the
representation choices that the report leaves open, using base R4.

The preview takes existing Patient and Encounter IDs and checks their
relationship. The consultation must bind that context before capture in
the authenticated workflow.

## Historical blood-pressure publishing test

The initial end-to-end test sent a single clinician-stated blood pressure.
The current Clinical page uses the multi-resource workflow above.

With Docker already available, start the [HAPI JPA starter](https://github.com/hapifhir/hapi-fhir-jpaserver-starter):

```powershell
docker run --name pulsepak-fhir -p 127.0.0.1:8080:8080 -e hapi.fhir.fhir_version=R4 hapiproject/hapi:latest
```

From the PulsePak repository root, start FastAPI with the base URL set in
its process environment:

```powershell
$env:PULSEPAK_FHIR_URL = 'http://127.0.0.1:8080/fhir'
.\backend\.venv\Scripts\python.exe backend/run_main_app.py
```

The target server must expose `$validate` and support FHIR transactions
with client-supplied IDs. Existing local edits and deletion affect the
PulsePak draft only. Corrections to published resources are a separate
workflow.

## Live verification

On 7 December 2026, the PulsePak publication route was exercised against
local HAPI FHIR 9.0.0 serving FHIR R4 4.0.1. The test used a disposable
PulsePak store and a synthetic approved draft. HAPI created
`Observation/1004` for `Patient/1002` and `Encounter/1003`. The retry
returned the same ID, a search by its publication identifier returned
exactly one match, and read-back confirmed 120/80 mmHg and both references.
The HAPI server package came from the official container image and ran
under portable OpenJDK 21 on Windows. No real patient data was published.
