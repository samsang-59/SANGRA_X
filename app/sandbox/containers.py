"""Runs ONE command in ONE new Docker container, then removes it.

No decisions here: it only reports what happened.
"""
import asyncio
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from app import config

OUTPUT_KEPT = 200_000  # bytes from the end of the output
LABEL = "sangrax"      # so that left-over containers can be found


@dataclass
class ContainerRun:
    exit_code: int | None  # None: Docker itself could not run it, or we stopped it
    output: str
    seconds: float
    timed_out: bool = False
    out_of_memory: bool = False


def command_line(name: str, command: list[str], mounts: dict[str, Path], network: bool) -> list[str]:
    args = ["docker", "run", "--name", name, "--label", LABEL,
            "--cpus", config.CONTAINER_CPUS,
            "--memory", config.CONTAINER_MEMORY, "--memory-swap", config.CONTAINER_MEMORY,
            "--pids-limit", "512", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges"]
    if not network:
        args += ["--network", "none"]
    for target, source in mounts.items():
        args += ["--mount", f"type=bind,source={source},target={target}"]
    return args + ["-w", "/work", config.MAVEN_IMAGE] + command


def _docker(*args: str) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=60).stdout


def _tail(file) -> str:
    size = file.seek(0, 2)
    file.seek(max(0, size - OUTPUT_KEPT))
    return file.read().decode("utf-8", errors="replace")


def _run(name: str, args: list[str], timeout: int) -> ContainerRun:
    started = time.monotonic()
    with tempfile.TemporaryFile() as log:
        try:
            process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
        except OSError as error:  # docker is not installed
            return ContainerRun(None, str(error), 0.0)
        try:
            try:
                code = process.wait(timeout)
            except subprocess.TimeoutExpired:
                _docker("rm", "-f", name)  # stop the box, not only our command
                process.wait(60)
                return ContainerRun(None, _tail(log), time.monotonic() - started, timed_out=True)
            seconds = time.monotonic() - started
            oom = _docker("inspect", "-f", "{{.State.OOMKilled}}", name).strip() == "true"
            if code == 125:  # docker's own code for "could not start the container"
                code = None
            return ContainerRun(code, _tail(log), seconds, out_of_memory=oom)
        finally:
            _docker("rm", "-f", name)


def _remove_leftovers() -> None:
    try:
        ids = _docker("ps", "-aq", "--filter", f"label={LABEL}").split()
        if ids:
            _docker("rm", "-f", *ids)
    except (OSError, subprocess.TimeoutExpired):  # no Docker: nothing can be running
        pass


async def remove_leftovers() -> None:
    """After a crash or restart, stop containers nobody is waiting for."""
    await asyncio.to_thread(_remove_leftovers)


async def run(command: list[str], mounts: dict[str, Path], network: bool,
              timeout: int) -> ContainerRun:
    """Runs in a thread, so the server keeps serving (works on Windows too)."""
    name = f"{LABEL}-{uuid.uuid4().hex[:12]}"
    args = command_line(name, command, mounts, network)
    try:
        return await asyncio.to_thread(_run, name, args, timeout)
    except asyncio.CancelledError:  # server is stopping
        _docker("rm", "-f", name)
        raise
