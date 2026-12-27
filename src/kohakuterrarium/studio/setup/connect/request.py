"""What the user chose, and what it resolves to."""

from dataclasses import dataclass

from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.types import LLMBackend

SIGN_INS = ("codex", "openrouter")
# The kinds of API an own address can have, by the provider type that speaks them.
APIS = {"openai": "openai", "responses": "codex", "anthropic": "anthropic"}
KINDS = ("env", "key", "server", "program", *SIGN_INS, *login_consent.SOURCES)


@dataclass(frozen=True)
class ConnectRequest:
    """One choice of the user. ``key`` is never logged, shown or repeated.

    ``api`` is one of :data:`APIS`; empty takes what the address says. ``beside``
    adds to what answers already: the default model and the first creature stay.
    ``signed_in`` goes on with the sign-in that an earlier attempt made. ``way`` is how
    to sign in with ChatGPT, one of ``llm.codex.sign_in.flow.WAYS``; empty takes the
    browser on the ``same_computer`` and else a code. ``after`` is the attempt whose key
    goes on, for a screen that was loaded again and has none.
    """

    kind: str
    provider: str = ""
    key: str = ""
    base_url: str = ""
    model: str = ""
    api: str = ""
    same_computer: bool = False
    beside: bool = False
    signed_in: bool = False
    way: str = ""
    after: str = ""

    def __repr__(self) -> str:
        return f"ConnectRequest(kind={self.kind!r}, provider={self.provider!r})"


@dataclass(frozen=True)
class Target:
    """Where the check goes and what is saved once it succeeded.

    ``login`` names the other application whose login is used, and ``fresh`` is a
    sign-in that was made for this attempt; ``elsewhere`` are
    other places where the service of a typed address may be.
    """

    provider: str
    base_url: str = ""
    backend: LLMBackend | None = None
    key: str = ""
    login: str = ""
    signed_in: bool = False
    fresh: bool = False
    starts_program: bool = False
    elsewhere: tuple["Target", ...] = ()

    def __repr__(self) -> str:
        return f"Target(provider={self.provider!r}, base_url={self.base_url!r})"


__all__ = ["APIS", "ConnectRequest", "KINDS", "SIGN_INS", "Target"]
