"""Why a sign-in did not work."""

from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.sign_in.words import text

DETAIL_LIMIT = 300
# Shown wherever a code to enter is shown.
CODE_WARNING = (
    "Continue only if you started this sign-in in KohakuTerrarium. "
    "If a website or another person gave you this code, cancel."
)


class NoCallbackPort(OSError):
    """None of the ports a sign-in may come back to is free."""


class SignInFailed(KTError, RuntimeError):
    """A sign-in with ``service`` that ended without a login.

    ``kind`` names a cause in ``words.py``; ``detail`` is what the service said,
    ``response`` its answer, and ``told`` the whole message where that is known better.
    """

    def __init__(
        self,
        kind: str,
        detail: str = "",
        *,
        service: str,
        told: str = "",
        response: Any = None,
    ) -> None:
        self.kind = kind
        self.detail = " ".join(detail.split())[:DETAIL_LIMIT]
        self.response = response
        self.said = self.detail if response is not None else ""
        cause = text(f"cause.{kind}", service=service)
        super().__init__(told or (f"{cause} ({self.detail})" if self.detail else cause))


__all__ = ["CODE_WARNING", "NoCallbackPort", "SignInFailed"]
