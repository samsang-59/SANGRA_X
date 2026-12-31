"""Checks only the SHAPE of the request. No database."""
import tempfile
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app import config


def check_description(text: str) -> str:
    text = text.strip()
    if not text:
        raise HTTPException(400, "bug description is empty")
    if len(text) > 5000:
        raise HTTPException(400, "bug description is longer than 5000 characters")
    return text


async def save_zip(upload: UploadFile) -> Path:
    """Write the upload to a temporary file, at most MAX_ZIP_BYTES."""
    size = 0
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as out:
        while chunk := await upload.read(1024 * 1024):
            size += len(chunk)
            if size > config.MAX_ZIP_BYTES:
                out.close()
                Path(out.name).unlink()
                raise HTTPException(413, "ZIP is larger than 20 MB")
            out.write(chunk)
    return Path(out.name)
