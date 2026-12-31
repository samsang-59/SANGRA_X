import io
import stat
import zipfile

import httpx

from app import config, db
from app.main import app
from app.repositories import runRepo


def make_zip(files: dict, link: str | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
        if link:
            info = zipfile.ZipInfo(link)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(info, "/etc/passwd")
    return buf.getvalue()


GOOD = make_zip({"pom.xml": "<project/>", "src/Main.java": "class Main {}"})


async def post(data: bytes, confirm=False, bug="login fails"):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/runs", files={"project": ("p.zip", data)},
                                 data={"bug_description": bug, "confirm_replace": str(confirm)})


async def set_status(status):
    async with db.pool.acquire() as conn:
        await conn.execute("UPDATE runs SET status = $1", status)


async def test_good_project():
    r = await post(GOOD)
    assert r.status_code == 201
    clean = config.RUNS_DIR / str(r.json()["runId"]) / "clean"
    assert (clean / "pom.xml").is_file() and (clean / "src/Main.java").is_file()


async def test_one_top_folder():
    r = await post(make_zip({"shop/pom.xml": "<project/>", "shop/A.java": "x"}))
    assert r.status_code == 201
    assert (config.RUNS_DIR / str(r.json()["runId"]) / "clean" / "pom.xml").is_file()


async def test_not_maven():
    assert (await post(make_zip({"Main.java": "x"}))).status_code == 400


async def test_not_a_zip():
    assert (await post(b"hello")).status_code == 400


async def test_path_traversal():
    r = await post(make_zip({"pom.xml": "x", "../../evil.txt": "x"}))
    assert r.status_code == 400


async def test_symlink():
    assert (await post(make_zip({"pom.xml": "x"}, link="shortcut"))).status_code == 400


async def test_too_many_files(monkeypatch):
    monkeypatch.setattr(config, "MAX_FILES", 3)
    r = await post(make_zip({"pom.xml": "x", "a": "1", "b": "2", "c": "3"}))
    assert r.status_code == 413


async def test_too_big_unzipped(monkeypatch):
    monkeypatch.setattr(config, "MAX_UNZIPPED_BYTES", 1000)
    assert (await post(make_zip({"pom.xml": "x" * 5000}))).status_code == 413


async def test_empty_description():
    assert (await post(GOOD, bug="   ")).status_code == 400


async def test_active_run_blocks():
    await post(GOOD)
    assert (await post(GOOD, confirm=True)).status_code == 409


async def test_replace_finished_run():
    first = (await post(GOOD)).json()["runId"]
    await set_status("successful")
    assert (await post(GOOD)).status_code == 409
    r = await post(GOOD, confirm=True)
    assert r.status_code == 201
    assert not (config.RUNS_DIR / str(first)).exists()


async def test_replace_read_only_folder():
    """OneDrive marks folders read-only; the old run's folder must still be removed."""
    first = (await post(GOOD)).json()["runId"]
    old = config.RUNS_DIR / str(first)
    for folder in (old / "clean" / "src", old / "clean", old):
        folder.chmod(stat.S_IREAD | stat.S_IEXEC)
    await set_status("successful")
    assert (await post(GOOD, confirm=True)).status_code == 201
    assert not old.exists()


async def test_database_down(monkeypatch):
    async def cannot_connect(user_id):
        raise ConnectionRefusedError("database is down")

    monkeypatch.setattr(runRepo, "get_open_run", cannot_connect)
    r = await post(GOOD)
    assert r.status_code == 503
    assert "database" not in r.text  # no technical detail for the user
