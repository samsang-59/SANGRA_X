from dataclasses import dataclass


@dataclass
class AiReply:
    """code is one of:
      ok              text holds the reply
      ai_unavailable  no provider answered; try again later
      call_limit      this run has used all its AI calls
      searcher_limit  the searcher has used its share; ask the user where the bug is
    """
    code: str
    text: str = ""
