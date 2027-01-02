"""Turns the service's result into an HTTP reply."""
import json

from fastapi import HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from app.services import eventService, runService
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
    "not_retryable": (409, "this run is not waiting for the AI, so there is nothing to retry"),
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


async def retry_run(user_id: int, run_id: int):
    result = await runService.retry_run(user_id, run_id)
    if result.code == "retrying":
        return {"runId": run_id, "status": "queued"}
    status, message = ERRORS[result.code]
    raise HTTPException(status, message)


def _sse(event: tuple) -> str:
    """One event in the text format the browser's EventSource understands."""
    if event[0] == "ping":
        return ": ping\n\n"
    if event[0] == "step":
        _, number, message = event
        return f"id: {number}\nevent: step\ndata: {json.dumps({'message': message})}\n\n"
    _, status, wait_reason = event
    return f"event: end\ndata: {json.dumps({'status': status, 'waitReason': wait_reason})}\n\n"


async def watch_run(user_id: int, run_id: int, after: int):
    events = await eventService.watch(user_id, run_id, after)
    if events is None:
        status, message = ERRORS["not_found"]
        raise HTTPException(status, message)
    return StreamingResponse(
        (_sse(event) async for event in events),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def current_run(user_id: int):
    run = await runService.current_run(user_id)
    if run is None:
        return {"run": None}
    return {"run": {"runId": run["id"], "status": run["status"], "waitReason": run["wait_reason"]}}
