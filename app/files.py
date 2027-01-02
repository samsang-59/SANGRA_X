"""Small file helpers shared by the services."""
import logging
import os
import shutil
import stat
from pathlib import Path

log = logging.getLogger(__name__)


def remove_folder(folder) -> None:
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
