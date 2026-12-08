"""Patient-facing API for the Android demo: authenticated link and own-record read.

Every route requires a verified Firebase ID token. The account is identified
only by the token's `sub`; a read never accepts a patient ID. Existing doctor
routes are unchanged in this milestone.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from .auth import Account, account_dependency
from .patients import LinkOutcome, Patients

NO_STORE = {"Cache-Control": "no-store"}

# Error code -> (HTTP status, message shown to the patient). Wrong codes and unknown
# patient IDs share one answer so the endpoint does not reveal which IDs exist.
LINK_ERRORS = {
    LinkOutcome.INVALID_CODE: (403, "The patient ID or linking code is incorrect."),
    LinkOutcome.CODE_EXPIRED: (403, "This linking code has expired. Ask the clinic for a new one."),
    LinkOutcome.CODE_USED: (409, "This linking code has already been used. Ask the clinic for a new one."),
    LinkOutcome.ACCOUNT_ALREADY_LINKED: (409, "This account is already linked to a patient record."),
    LinkOutcome.PATIENT_ALREADY_LINKED: (409, "This patient record is already linked to another account. Contact the clinic."),
    LinkOutcome.TOO_MANY_ATTEMPTS: (429, "Too many incorrect attempts. Ask the clinic for a new linking code."),
}


class LinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    patient_id: str = Field(min_length=1, max_length=64)
    link_code: str = Field(min_length=1, max_length=32)


def record_response(patients: Patients, sub: str):
    record = patients.record_for_account(sub)
    body = ({"status": "linked", "patient": record.model_dump()} if record
            else {"status": "unlinked", "patient": None})
    return JSONResponse(body, headers=NO_STORE)


def patient_router(patients: Patients, verifier) -> APIRouter:
    router = APIRouter(prefix="/api/me", tags=["patient"])
    require_account = account_dependency(verifier)

    @router.get("/patient-record")
    def patient_record(account: Account = Depends(require_account)):
        return record_response(patients, account.sub)

    @router.post("/link")
    async def link(body: LinkRequest, account: Account = Depends(require_account)):
        # scrypt verification is deliberately slow; keep it off the event loop.
        outcome = await run_in_threadpool(patients.claim, account.sub, body.patient_id.strip(), body.link_code)
        if outcome is LinkOutcome.LINKED:
            return record_response(patients, account.sub)
        status, message = LINK_ERRORS[outcome]
        return JSONResponse({"detail": message, "error": outcome.value}, status_code=status, headers=NO_STORE)

    return router
