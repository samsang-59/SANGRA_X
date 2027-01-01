"""The searcher's tools, and the rule that it stays inside the run's folder."""
import pytest

from app.services import codeService


@pytest.fixture
def root(tmp_path):
    clean = tmp_path / "runs" / "7" / "clean"
    (clean / "src").mkdir(parents=True)
    (clean / "pom.xml").write_text("<project/>")
    (clean / "src" / "Cart.java").write_text("class Cart {\n  int Discount;\n}\n")
    (clean / "app.properties").write_text("password=secret")
    (tmp_path / ".env").write_text("KEY=secret")
    other = tmp_path / "runs" / "8" / "clean"
    other.mkdir(parents=True)
    (other / "Other.java").write_text("class Other {}")
    return clean


async def test_list_shows_only_code(root):
    result = await codeService.list_files(root)
    assert result.text.splitlines() == ["pom.xml", "src/Cart.java"]


async def test_search_gives_file_and_line(root):
    result = await codeService.search(root, "discount")
    assert result.text == "src/Cart.java:2: int Discount;"
    assert (await codeService.search(root, "payment")).code == "not_found"


async def test_read_numbers_the_lines(root):
    result = await codeService.read(root, "src/Cart.java")
    assert result.text.splitlines()[0] == "1: class Cart {"


async def test_long_file_is_read_in_parts(root):
    (root / "Big.java").write_text("\n".join("x" for _ in range(250)))
    assert "read again from line 201" in (await codeService.read(root, "Big.java")).text
    assert (await codeService.read(root, "Big.java", 201)).text.count("\n") == 49


@pytest.mark.parametrize("path", ["../../../.env", "../../8/clean/Other.java"])
async def test_cannot_leave_the_run_folder(root, path):
    result = await codeService.read(root, path)
    assert (result.code, result.text) == ("outside_project", "")


async def test_full_path_is_refused(root):
    secret = root.parents[2] / ".env"
    assert (await codeService.read(root, str(secret))).code == "outside_project"


async def test_other_file_types_are_refused(root):
    assert (await codeService.read(root, "app.properties")).code == "not_allowed"
    assert (await codeService.read(root, "src/Missing.java")).code == "not_found"
