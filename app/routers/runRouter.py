from fastapi import APIRouter, Depends, File, Form, Header, UploadFile

from app.controllers import runController
from app.middleware.auth import current_user_id

router = APIRouter()


@router.post("/runs", status_code=201)
async def submit_run(
    project: UploadFile = File(...),
    bug_description: str = Form(...),
    confirm_replace: bool = Form(False),
    user_id: int = Depends(current_user_id),
):
    return await runController.submit_run(user_id, project, bug_description, confirm_replace)


@router.get("/runs/current")
async def current_run(user_id: int = Depends(current_user_id)):
    return await runController.current_run(user_id)


@router.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: int, user_id: int = Depends(current_user_id)):
    return await runController.cancel_run(user_id, run_id)


@router.post("/runs/{run_id}/retry")
async def retry_run(run_id: int, user_id: int = Depends(current_user_id)):
    return await runController.retry_run(user_id, run_id)


@router.get("/runs/{run_id}/events")
async def watch_run(
    run_id: int,
    after: int = 0,
    last_event_id: int | None = Header(None),  # sent by the browser when it reconnects
    user_id: int = Depends(current_user_id),
):
    return await runController.watch_run(user_id, run_id, max(after, last_event_id or 0))
