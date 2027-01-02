"""Maven service with a fake container: what goes in the box, and how results are read."""
import pytest

from app.sandbox import containers
from app.services import mavenService

PASS = '<testcase classname="CartTest" name="adds"/>'
FAIL = '<testcase classname="CartTest" name="total"><failure message="expected 90"/></testcase>'


@pytest.fixture
def run_dir(tmp_path):
    clean = tmp_path / "clean"
    (clean / "src" / "main" / "java").mkdir(parents=True)
    (clean / "pom.xml").write_text("<project/>")
    (clean / "src" / "main" / "java" / "Secret.java").write_text("class Secret {}")
    (clean / "target" / "surefire-reports").mkdir(parents=True)
    (clean / "target" / "surefire-reports" / "TEST-old.xml").write_text(f"<testsuite>{PASS}</testsuite>")
    return tmp_path


def fake_box(monkeypatch, exit_code=0, output="", cases="", seen=None, **flags):
    async def run(command, mounts, network, timeout):
        work = mounts["/work"]
        if seen is not None:
            seen.update(network=network, command=command,
                        files=sorted(p.name for p in work.rglob("*") if p.is_file()))
        if cases:
            reports = work / "target" / "surefire-reports"
            reports.mkdir(parents=True)
            (reports / "TEST-CartTest.xml").write_text(f"<testsuite>{cases}</testsuite>")
        return containers.ContainerRun(exit_code, output, 2.0, **flags)
    monkeypatch.setattr(containers, "run", run)


async def test_the_internet_box_gets_only_pom_xml_and_our_empty_class(run_dir, monkeypatch):
    seen = {}
    fake_box(monkeypatch, seen=seen)
    assert (await mavenService.download(run_dir)).code == "ready"
    assert seen["network"] and seen["files"] == ["SangraxWarmupTest.java", "pom.xml"]


async def test_tests_run_offline_on_a_copy_without_old_reports(run_dir, monkeypatch):
    seen = {}
    fake_box(monkeypatch, seen=seen)
    assert (await mavenService.run_tests(run_dir)).code == "no_tests"
    assert not seen["network"] and "-o" in seen["command"]
    assert "TEST-old.xml" not in seen["files"]
    assert not (run_dir / "work").exists()


async def test_each_test_is_reported_by_name(run_dir, monkeypatch):
    fake_box(monkeypatch, exit_code=1, cases=PASS + FAIL)
    result = await mavenService.run_tests(run_dir)
    assert result.code == "finished"
    assert [(c.name, c.status, c.message) for c in result.cases] == [
        ("CartTest.adds", "passed", ""), ("CartTest.total", "failed", "expected 90")]


@pytest.mark.parametrize("box, code", [
    (dict(exit_code=1, output="[ERROR] COMPILATION ERROR :"), "compile_error"),
    (dict(exit_code=1, output="[ERROR] bad pom"), "build_failed"),
    (dict(exit_code=1, output="[ERROR] Cannot access central in offline mode"), "download_failed"),
    (dict(exit_code=None, timed_out=True), "timeout"),
    (dict(exit_code=137, out_of_memory=True), "out_of_memory"),
    (dict(exit_code=1, output="java.lang.OutOfMemoryError: Java heap space"), "out_of_memory"),
    (dict(exit_code=None, output="cannot connect to Docker"), "runner_error")])
async def test_what_can_go_wrong(run_dir, monkeypatch, box, code):
    fake_box(monkeypatch, **box)
    assert (await mavenService.run_tests(run_dir)).code == code


@pytest.mark.parametrize("output, code", [
    ("[ERROR] Could not transfer artifact a:b from central", "download_failed"),
    ("[ERROR] Could not find artifact a:wrong-name in central", "build_failed")])
async def test_network_trouble_and_a_wrong_library_differ(run_dir, monkeypatch, output, code):
    fake_box(monkeypatch, exit_code=1, output=output)
    assert (await mavenService.download(run_dir)).code == code


def test_the_box_is_limited_and_has_no_network_for_tests(tmp_path):
    line = " ".join(containers.command_line("x", ["mvn"], {"/work": tmp_path}, network=False))
    for part in ["--network none", "--cpus 1", "--memory 1g", "--cap-drop ALL"]:
        assert part in line
    assert "--network" not in containers.command_line("x", ["mvn"], {}, network=True)
