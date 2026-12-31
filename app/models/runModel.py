from dataclasses import dataclass


@dataclass
class SubmitResult:
    """What the service returns. No HTTP here: the controller decides what it means.

    code is one of:
      created         run made (run_id is set)
      run_active      a run is queued, running or waiting
      confirm_needed  a successful/failed run is open, user has not agreed to replace it
      bad_zip         the file is not a readable ZIP
      unsafe_zip      path traversal or a symbolic link
      too_large       too many files, or too big when unzipped
      not_maven       no pom.xml
    """
    code: str
    run_id: int | None = None
