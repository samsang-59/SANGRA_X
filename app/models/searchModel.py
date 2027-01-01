from dataclasses import dataclass


@dataclass
class SearchResult:
    """code is one of:
      found           location holds file, function, line, reason
      not_found       the AI could not find it; ask the user for more details
      bad_reply       the AI kept replying wrongly
      searcher_limit  the searcher used its 15 calls; ask the user where the bug is
      call_limit      the run has no AI calls left
      ai_unavailable  no provider answered; try again later
    """
    code: str
    location: dict | None = None
