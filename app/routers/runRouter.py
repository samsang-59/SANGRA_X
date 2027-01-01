from fastapi import APIRouter, Depends, File, Form, UploadFile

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


@router.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: int, user_id: int = Depends(current_user_id)):
    return await runController.cancel_run(user_id, run_id)
