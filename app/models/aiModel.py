from dataclasses import dataclass


@dataclass
class AiReply:
    """code is one of:
      ok              text holds the reply
      ai_unavailable  no provider answered; try again later
      call_limit      this run has used all its AI calls
    """
    code: str
    text: str = ""
