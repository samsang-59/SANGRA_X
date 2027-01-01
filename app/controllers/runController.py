"""Turns the service's result into an HTTP reply."""
from fastapi import HTTPException, UploadFile

from app.services import runService
from app.validators import runValidator

ERRORS = {
    "run_active": (409, "you already have an active run"),
    "confirm_needed": (409, "a finished run is open; send confirm_replace=true to delete it"),
    "bad_zip": (400, "not a readable ZIP"),
    "unsafe_zip": (400, "ZIP contains unsafe paths or links"),
    "too_large": (413, "project is too large when unzipped"),
    "not_maven": (400, "no pom.xml: only Java Maven projects are supported"),
    "not_found": (404, "run not found"),
    "still_working": (409, "the run is still working; try again when it stops"),
    "already_finished": (409, "this run has already finished; you can start a new one"),
}


async def submit_run(user_id: int, project: UploadFile, bug_description: str, confirm_replace: bool):
    description = runValidator.check_description(bug_description)
    zip_path = await runValidator.save_zip(project)
    try:
        result = await runService.submit_bug(user_id, zip_path, description, confirm_replace)
    finally:
        zip_path.unlink(missing_ok=True)

    if result.code == "created":
        return {"runId": result.run_id, "status": "queued"}
    status, message = ERRORS[result.code]
    raise HTTPException(status, message)


async def cancel_run(user_id: int, run_id: int):
    result = await runService.cancel_run(user_id, run_id)
    if result.code == "cancelled":
        return {"runId": run_id, "status": "cancelled"}
    status, message = ERRORS[result.code]
    raise HTTPException(status, message)
