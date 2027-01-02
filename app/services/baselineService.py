"""The baseline: the project's own tests, run before anything is changed."""
import logging
from dataclasses import asdict
from pathlib import Path

from app.models.mavenModel import MavenResult
from app.repositories import runRepo
from app.services import mavenService

log = logging.getLogger(__name__)

# Trying again can help: the problem is not in the project.
RETRY_LATER = {
    "download_failed": "could not download the libraries; press Retry in a few minutes",
    "timeout": "downloading the libraries took too long; press Retry",
    "runner_error": "our test machine is not available; press Retry later",
}
# The project must change, so the run stops.
DOWNLOAD_FAILED = {
    "build_failed": "Maven cannot read this project; check pom.xml and start a new run",
    "out_of_memory": "Maven ran out of memory on this project",
}
TESTS_FAILED = {
    "compile_error": "your project does not compile; fix that and start a new run",
    "build_failed": "Maven could not run your tests",
    "timeout": "your tests took too long, so they were stopped",
    "out_of_memory": "your tests used more than the allowed memory",
    "download_failed": "a library was missed while downloading; this is a limit on our side",
}


def _short(detail: str) -> str:
    return "\n".join(detail.splitlines()[:6])[:800]


def _summary(result: MavenResult) -> str:
    if result.code == "no_tests":
        return "your project has no tests yet"
    count = {s: sum(c.status == s for c in result.cases) for s in ("passed", "failed", "skipped")}
    text = f"your tests: {count['passed']} passed"
    if count["failed"]:
        text += f", {count['failed']} already failing"
    if count["skipped"]:
        text += f", {count['skipped']} skipped"
    return text


async def prepare(run_id: int, run_dir: Path, say) -> tuple[str, str | None, str] | None:
    """None: go on with the run. Else (status, wait reason, message) to end it with."""
    if await runRepo.get_baseline(run_id):
        return None  # done before a restart or a retry

    await say("downloading libraries")
    result = await mavenService.download(run_dir)
    if result.code == "timeout":
        return "waiting", "setup_failed", RETRY_LATER["timeout"]
    if result.code == "ready":
        await say("running your existing tests")
        result = await mavenService.run_tests(run_dir)
        if result.code in ("finished", "no_tests"):
            await runRepo.save_baseline(run_id, asdict(result))
            await say(_summary(result))
            return None
        failures = TESTS_FAILED
    else:
        failures = DOWNLOAD_FAILED if result.code in DOWNLOAD_FAILED else RETRY_LATER

    if result.code == "runner_error":
        log.error("run %s: %s", run_id, result.detail)  # ours: not shown to the user
        return "waiting", "setup_failed", RETRY_LATER["runner_error"]
    if failures is RETRY_LATER:
        return "waiting", "setup_failed", RETRY_LATER[result.code]
    if result.detail:
        await say(_short(result.detail))
    return "failed", None, failures[result.code]
