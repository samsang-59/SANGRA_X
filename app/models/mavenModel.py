from dataclasses import dataclass, field


@dataclass
class CaseResult:
    """One test method."""
    name: str          # Class.method
    status: str        # passed | failed | skipped
    message: str = ""  # why it failed


@dataclass
class MavenResult:
    """What a download or a test run produced.

    code is one of:
      ready            libraries downloaded (download only)
      finished         tests ran; see cases
      no_tests         the project has no tests
      compile_error    the code does not compile
      build_failed     Maven stopped for another reason (for example a broken pom.xml)
      download_failed  libraries could not be fetched
      timeout          stopped by our timer
      out_of_memory    crossed the memory limit
      runner_error     our fault, for example Docker is not running
    """
    code: str
    cases: list[CaseResult] = field(default_factory=list)
    seconds: float = 0.0
    detail: str = ""   # the error lines, for the user
