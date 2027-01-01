"""What the searcher may do with a project: list, search and read its code.

The AI only sends text. These functions are the only way it reaches the disk,
and `root` is always one run's clean folder.
"""
import asyncio
from pathlib import Path

from app.models.codeModel import CodeResult

MAX_MATCHES = 30        # per search
MAX_READ_LINES = 200    # per read


def _is_allowed(path: Path) -> bool:
    # Only source code and pom.xml: other files may hold passwords or keys.
    return path.suffix == ".java" or path.name == "pom.xml"


def _inside(root: Path, path: Path) -> bool:
    return path.resolve().is_relative_to(root.resolve())


def _code_files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*")
                  if p.is_file() and _is_allowed(p) and _inside(root, p))


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def _list_files(root: Path) -> CodeResult:
    names = [p.relative_to(root).as_posix() for p in _code_files(root)]
    return CodeResult("ok", "\n".join(names))


def _search(root: Path, word: str) -> CodeResult:
    word = word.strip().lower()
    if not word:
        return CodeResult("not_found")
    matches = []
    for path in _code_files(root):
        for number, line in enumerate(_lines(path), start=1):
            if word in line.lower():
                name = path.relative_to(root).as_posix()
                matches.append(f"{name}:{number}: {line.strip()[:200]}")
                if len(matches) == MAX_MATCHES:
                    matches.append("(more matches not shown; search a more exact word)")
                    return CodeResult("ok", "\n".join(matches))
    return CodeResult("ok", "\n".join(matches)) if matches else CodeResult("not_found")


def _read(root: Path, file: str, start: int) -> CodeResult:
    try:
        path = (root / file).resolve()      # join, and work out where ".." really leads
        if not _inside(root, path):         # check where we landed
            return CodeResult("outside_project")
        if not _is_allowed(path):
            return CodeResult("not_allowed")
        if not path.is_file():
            return CodeResult("not_found")
    except (ValueError, OSError):           # a name the computer cannot use
        return CodeResult("not_found")

    lines = _lines(path)
    start = max(start, 1)
    shown = lines[start - 1:start - 1 + MAX_READ_LINES]
    text = "\n".join(f"{start + i}: {line}" for i, line in enumerate(shown))
    left = len(lines) - (start - 1 + len(shown))
    if left > 0:
        text += f"\n({left} more lines; read again from line {start + len(shown)})"
    return CodeResult("ok", text)


# Disk work runs in a thread so that other requests are not blocked.
async def list_files(root: Path) -> CodeResult:
    return await asyncio.to_thread(_list_files, root)


async def search(root: Path, word: str) -> CodeResult:
    return await asyncio.to_thread(_search, root, word)


async def read(root: Path, file: str, start: int = 1) -> CodeResult:
    return await asyncio.to_thread(_read, root, file, start)
