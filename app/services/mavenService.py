"""Runs a run's Maven project safely. Returns a MavenResult; never decides what happens next.

  download   internet ON, sees only pom.xml files -> libraries go to <run>/m2
  run_tests  internet OFF, a copy of the code    -> reads the test reports
"""
import asyncio
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from app import config
from app.files import remove_folder
from app.models.mavenModel import CaseResult, MavenResult
from app.sandbox import containers

MAX_REPORT_BYTES = 5 * 1024 * 1024
_slots = asyncio.Semaphore(config.TEST_SLOTS)

MVN = ["mvn", "-B", "-ntp", "-Dmaven.repo.local=/m2"]


def _copy_poms(clean: Path, box: Path) -> None:
    """Only pom.xml files go into the box that has internet."""
    for pom in clean.rglob("pom.xml"):
        target = box / pom.relative_to(clean)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(pom, target)
        # An empty class of our own. With it Maven also downloads the test runner,
        # which it would otherwise look for only later, without internet.
        # Its name must end in "Test", or Maven thinks there is nothing to run.
        warmup = target.parent / "src" / "test" / "java" / "SangraxWarmupTest.java"
        warmup.parent.mkdir(parents=True, exist_ok=True)
        warmup.write_text("public class SangraxWarmupTest {}\n")


def _error_lines(output: str, limit: int = 20) -> str:
    lines = [line for line in output.splitlines() if line.startswith("[ERROR]")]
    return "\n".join(lines[:limit]) or "\n".join(output.splitlines()[-limit:])


def _read_reports(work: Path) -> list[CaseResult]:
    """The test code can write anything here, so trust nothing: no links, no huge files."""
    cases = []
    for report in sorted(work.rglob("surefire-reports/TEST-*.xml")):
        if not report.resolve().is_relative_to(work.resolve()) or report.is_symlink():
            continue
        if report.stat().st_size > MAX_REPORT_BYTES:
            continue
        try:
            root = ET.parse(report).getroot()
        except ET.ParseError:
            continue
        for case in root.iter("testcase"):
            name = f"{case.get('classname')}.{case.get('name')}"
            problem = case.find("failure")
            if problem is None:
                problem = case.find("error")
            if problem is not None:
                message = problem.get("message") or problem.get("type") or ""
                cases.append(CaseResult(name, "failed", message[:500]))
            elif case.find("skipped") is not None:
                cases.append(CaseResult(name, "skipped"))
            else:
                cases.append(CaseResult(name, "passed"))
    return cases


def _problem(run: containers.ContainerRun) -> MavenResult | None:
    """Problems with the box itself, the same for both kinds of run."""
    detail = _error_lines(run.output)
    if run.timed_out:
        return MavenResult("timeout", seconds=run.seconds)
    if run.out_of_memory or "java.lang.OutOfMemoryError" in run.output:
        return MavenResult("out_of_memory", seconds=run.seconds, detail=detail)
    if run.exit_code is None:
        return MavenResult("runner_error", detail=run.output[-2000:])
    return None


async def download(run_dir: Path) -> MavenResult:
    box, repo = run_dir / "pombox", run_dir / "m2"
    remove_folder(box)
    repo.mkdir(parents=True, exist_ok=True)
    _copy_poms(run_dir / "clean", box)
    try:
        async with _slots:
            run = await containers.run(
                MVN + ["-U", "test"], {"/work": box, "/m2": repo},
                network=True, timeout=config.DOWNLOAD_TIMEOUT_SECONDS)
    finally:
        remove_folder(box)
    problem = _problem(run)
    if problem:
        return problem
    if run.exit_code != 0:
        # "Could not transfer": the network. A wrong library name says "Could not find"
        # instead, and trying again would not help.
        unreachable = "Could not transfer" in run.output
        return MavenResult("download_failed" if unreachable else "build_failed",
                           seconds=run.seconds, detail=_error_lines(run.output))
    return MavenResult("ready", seconds=run.seconds)


async def run_tests(run_dir: Path, source: str = "clean",
                    timeout: int = config.BASELINE_TIMEOUT_SECONDS) -> MavenResult:
    """Run the tests of <run>/<source> on a throw-away copy, with no internet."""
    work = run_dir / "work"
    remove_folder(work)
    # no old build output: its reports would look like ours
    shutil.copytree(run_dir / source, work, ignore=shutil.ignore_patterns("target", ".git"))
    try:
        async with _slots:
            run = await containers.run(
                MVN + ["-o", "test"], {"/work": work, "/m2": run_dir / "m2"},
                network=False, timeout=timeout)
        problem = _problem(run)
        if problem:
            return problem
        if "COMPILATION ERROR" in run.output:
            return MavenResult("compile_error", seconds=run.seconds, detail=_error_lines(run.output))
        if "in offline mode" in run.output:  # a library the download step missed
            return MavenResult("download_failed", seconds=run.seconds, detail=_error_lines(run.output))
        cases = _read_reports(work)
        # failing tests make Maven exit with 1; that is still a finished run
        if cases and (run.exit_code == 0 or any(c.status == "failed" for c in cases)):
            return MavenResult("finished", cases, run.seconds)
        if run.exit_code == 0:
            return MavenResult("no_tests", seconds=run.seconds)
        return MavenResult("build_failed", cases, run.seconds, _error_lines(run.output))
    finally:
        remove_folder(work)
