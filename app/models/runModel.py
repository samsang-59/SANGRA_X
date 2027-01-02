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


@dataclass
class CancelResult:
    """code is one of:
      cancelled         the waiting run and its folder are gone
      not_found         this user has no run with that id
      still_working     the run is queued or running; it cannot be cancelled yet
      already_finished  the run is successful or failed; nothing to cancel
    """
    code: str


@dataclass
class RetryResult:
    """code is one of:
      retrying          the run is queued again and continues from its notes
      not_found         this user has no run with that id
      still_working     already queued or running (for example Retry pressed twice)
      already_finished  the run is successful or failed
      not_retryable     waiting for something that only the user can give
    """
    code: str
