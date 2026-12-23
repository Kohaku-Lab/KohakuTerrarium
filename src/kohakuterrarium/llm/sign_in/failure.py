"""Why a sign-in did not work."""

from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.sign_in.words import text

DETAIL_LIMIT = 300


class NoCallbackPort(OSError):
    """None of the ports a sign-in may come back to is free."""


class SignInFailed(KTError, RuntimeError):
    """A sign-in with ``service`` that ended without a login.

    ``kind`` names a cause in ``words.py``; ``detail`` is what the service said.
    """

    def __init__(self, kind: str, detail: str = "", *, service: str) -> None:
        self.kind = kind
        self.detail = " ".join(detail.split())[:DETAIL_LIMIT]
        cause = text(f"cause.{kind}", service=service)
        super().__init__(f"{cause} ({self.detail})" if self.detail else cause)


__all__ = ["NoCallbackPort", "SignInFailed"]
