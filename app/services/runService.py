"""Business logic only.

No HTTP, no SQL. Return a SubmitResult (see models/runModel.py).
"""
import logging
import os
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path

from app import config
from app.repositories import runRepo
from app.services import directorService
from app.models.runModel import CancelResult, RetryResult, SubmitResult

log = logging.getLogger(__name__)


def _remove_folder(folder) -> None:
    """Delete a folder, even if it is read-only (OneDrive on Windows does that)."""
    def make_writable_and_retry(func, path, _error):
        try:
            os.chmod(os.path.dirname(path), stat.S_IRWXU)
            os.chmod(path, stat.S_IRWXU)
            func(path)
        except OSError:
            log.warning("could not delete %s", path)  # never fail silently

    if Path(folder).exists():
        shutil.rmtree(folder, onexc=make_writable_and_retry)


def _unzip(zip_path: Path, dest: Path) -> str | None:
    """Unzip safely into dest. Return an error code, or None if all went well."""
    try:
        with zipfile.ZipFile(zip_path) as archive:
            entries = archive.infolist()  # read the list only, nothing written yet
            if len(entries) > config.MAX_FILES:
                return "too_large"
            if sum(e.file_size for e in entries) > config.MAX_UNZIPPED_BYTES:
                return "too_large"
            root = dest.resolve()
            for entry in entries:
                if not (root / entry.filename).resolve().is_relative_to(root):
                    return "unsafe_zip"  # lands outside our folder
                if stat.S_ISLNK(entry.external_attr >> 16):
                    return "unsafe_zip"  # symbolic link (shortcut)
            archive.extractall(root)
    except (zipfile.BadZipFile, RuntimeError):  # broken or password protected
        return "bad_zip"
    return None


def _find_project(folder: Path) -> Path | None:
    """The folder with pom.xml: this one, or the single folder inside it. Else None."""
    if (folder / "pom.xml").is_file():
        return folder
    inside = [p for p in folder.iterdir() if p.name != "__MACOSX"]  # added by Mac zips
    if len(inside) == 1 and inside[0].is_dir() and (inside[0] / "pom.xml").is_file():
        return inside[0]
    return None


async def submit_bug(user_id: int, zip_path: Path, bug_description: str,
                     confirm_replace: bool) -> SubmitResult:
    """
    1. runRepo.get_open_run
         status queued / running / waiting        -> "run_active"
         successful / failed, not confirm_replace -> "confirm_needed"
    2. unzip into a temporary folder, checking:
         not a ZIP                                -> "bad_zip"
         a path that leaves the folder, a symlink -> "unsafe_zip"
         more than MAX_FILES or MAX_UNZIPPED_BYTES -> "too_large"
    3. pom.xml at the top (or inside one single top folder), else "not_maven"
    4. runRepo.create_run  (None means -> "run_active")
    5. if an old run was replaced, delete its folder
    6. move the project to  RUNS_DIR/<id>/clean   (if this fails: delete_run)
    7. return SubmitResult("created", run_id)
    The temporary folder must be removed in every case (try/finally).
    """
    # A. Is there already a run for this user?
    run = await runRepo.get_open_run(user_id)
    if run:
        if run["status"] in ("queued", "running", "waiting"):
            return SubmitResult("run_active")
        if not confirm_replace:  # successful or failed
            return SubmitResult("confirm_needed")

    # B. Unzip safely into a temporary folder
    temp = Path(tempfile.mkdtemp())
    try:
        error = _unzip(zip_path, temp)
        if error:
            return SubmitResult(error)

        # C. Is it a Maven project?
        project = _find_project(temp)
        if project is None:
            return SubmitResult("not_maven")

        # D. Save the run, then move the code into place
        run_id = await runRepo.create_run(
            user_id, bug_description, config.RUNS_DIR,
            replace_run_id=run["id"] if run else None)
        if run_id is None:  # another request got there first
            return SubmitResult("run_active")
        if run:  # the new run is saved, so the old folder can go
            _remove_folder(run["code_path"])

        target = config.RUNS_DIR / str(run_id) / "clean"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(project, target)
        except Exception:  # undo, so the user is not left blocked
            _remove_folder(target.parent)
            await runRepo.delete_run(run_id)
            raise
        directorService.start(run_id)  # do not wait for it
        return SubmitResult("created", run_id)
    finally:
        shutil.rmtree(temp, ignore_errors=True)


async def cancel_run(user_id: int, run_id: int) -> CancelResult:
    """Cancel a waiting run: delete the row first, then the folder it pointed to."""
    folder = await runRepo.delete_waiting_run(run_id, user_id)
    if folder:
        _remove_folder(folder)
        return CancelResult("cancelled")

    # Nothing was deleted. Find out why, to tell the user.
    run = await runRepo.get_open_run(user_id)
    if run is None or run["id"] != run_id:
        return CancelResult("not_found")  # also for another user's run
    if run["status"] in ("queued", "running"):
        return CancelResult("still_working")
    return CancelResult("already_finished")


async def retry_run(user_id: int, run_id: int) -> RetryResult:
    """Try again a run that stopped because no AI provider answered."""
    if await runRepo.requeue_run(run_id, user_id):
        directorService.start(run_id, "trying the AI again")
        return RetryResult("retrying")

    # Nothing changed. Find out why, to tell the user.
    run = await runRepo.get_open_run(user_id)
    if run is None or run["id"] != run_id:
        return RetryResult("not_found")  # also for another user's run
    if run["status"] in ("queued", "running"):
        return RetryResult("still_working")
    if run["status"] == "waiting":
        return RetryResult("not_retryable")
    return RetryResult("already_finished")


async def current_run(user_id: int) -> dict | None:
    """This user's one run, so the screen can find it again after a refresh."""
    run = await runRepo.get_open_run(user_id)
    if run is None:
        return None
    state = await runRepo.get_run(run["id"], user_id)
    return {"id": run["id"], **state} if state else None
