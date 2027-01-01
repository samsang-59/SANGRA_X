from dataclasses import dataclass


@dataclass
class CodeResult:
    """code is one of:
      ok               text holds the answer
      outside_project  the path leads out of this run's folder
      not_allowed      not a file the AI may see
      not_found        no such file, or no match
    """
    code: str
    text: str = ""
