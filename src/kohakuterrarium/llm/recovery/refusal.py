"""What it means when the service of a model says no, for everybody who tells it.

:func:`refusal_of` gives the :class:`Refusal` behind an error: one of the kinds of
``TITLES``, whose sentences clients translate, and the service's own words. An error
of a package says it itself with a dict ``refusal``; see :func:`stated_refusal`.
"""

import re
from dataclasses import asdict, dataclass, fields
from typing import Any

from kohakuterrarium.errors import (
    ForeignAnswerError,
    LLMNotConfiguredError,
    MediaReferenceError,
    ResponseStreamError,
    UnusableResponseError,
)
from kohakuterrarium.llm.profiles.backend_registry import package_backend
from kohakuterrarium.llm.profiles.companies import PROVIDERS, info
from kohakuterrarium.llm.profiles.types import model_identity_for
from kohakuterrarium.llm.recovery.errors import (
    NO_CREDIT,
    SPENT,
    ErrorClass,
    classify_openai_error,
    own_words,
    provider_error_text,
)
from kohakuterrarium.llm.recovery.outage import passing_fault
from kohakuterrarium.llm.recovery.outcome import declined_by_error

TITLES = {
    "key": "{service} does not accept the key",
    "sign_in": "{service} needs you to sign in",
    "expired": "Your sign-in at {service} has expired",
    "program": "{service} cannot be started",
    "credit": "The account at {service} has no credit left",
    "limit": "The limit of the account at {service} is used up",
    "model": "{service} does not offer {model} to this account",
    "region": "{service} does not serve this country",
    "context": "The conversation is too long for {model}",
    "content": "{service} refuses to answer this",
    "picture": "{service} cannot use a picture in this conversation",
    "size": "The request is too big for {service}",
    "address": "What answers at the address of {service} is not a model service",
    "busy": "{service} gets too many requests",
    "away": "{service} does not answer",
    "refused": "{service} refuses the request",
}

BAD_KEY = (
    "invalid_api_key",
    "incorrect api key",
    "api key not valid",
    "invalid x-api-key",
    "invalid api key",
)
NO_MODEL = (
    "model_not_found",
    "model not found",
    "does not exist",
    "not supported when using codex",
    "is not a valid model",
    "not_found_error",
    "no endpoints found",
)
REGION = (
    "unsupported_country",
    "user location is not supported",
    "not available in your",
)
_FLAGGED = (
    "invalid_prompt",
    "flagged",
    "requires moderation",
    "content management policy",
    "content_policy",
    "usage policy",
)
# Providers that KT uses with a sign-in and not with a key.
_SIGNED_IN = frozenset({"codex", "grok-subscription"})
_PLAIN = {
    kind: re.compile(
        re.escape(title)
        .replace(r"\{service\}", "(?P<service>.+?)")
        .replace(r"\{model\}", "(?P<model>.+?)")
        + r"\.(?: It said: (?P<said>.*))?"
    )
    for kind, title in TITLES.items()
}


@dataclass(frozen=True)
class Refusal:
    """One refusal: its ``kind``, whose it is and what the service ``said``.

    ``provider`` is the name in the settings, ``own`` whether the user entered its
    address, and ``page`` where the account is paid. ``note`` is what KT or a package
    adds, ``command`` signs in outside KT, and with ``again`` the message was not kept.
    """

    kind: str
    service: str
    provider: str = ""
    model: str = ""
    said: str = ""
    page: str = ""
    own: bool = False
    note: str = ""
    command: str = ""
    again: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {name: value for name, value in asdict(self).items() if value}

    @classmethod
    def of(cls, told: dict[str, Any]) -> "Refusal | None":
        """The one that :meth:`to_dict` gave; None when this KT does not know its kind."""
        if told.get("kind") not in TITLES:
            return None
        known = {f.name for f in fields(cls)}
        return cls(**{"service": "", **{k: v for k, v in told.items() if k in known}})

    def plain(self) -> str:
        """One line with the service's own words, for :func:`told_apart`, then the note."""
        title = TITLES[self.kind].format(service=self.service, model=self.model)
        line = f"{title}. It said: {self.said}" if self.said else f"{title}."
        return f"{line}\n{self.note}" if self.note else line


def told_apart(line: str) -> tuple[Refusal, str] | None:
    """The refusal that a line begins with :meth:`Refusal.plain`, and what follows it."""
    first, _, rest = line.partition("\n")
    for kind, pattern in _PLAIN.items():
        if found := pattern.fullmatch(first):
            names = {k: v for k, v in found.groupdict().items() if v}
            return Refusal(kind, names.pop("service", ""), **names), rest
    return None


def stated_refusal(exc: BaseException) -> dict[str, str]:
    """What an error says about itself in its attribute ``refusal``; empty without one.

    The dict has a ``kind`` of ``TITLES`` and may have ``said``, ``note`` and
    ``command`` of :class:`Refusal`.
    """
    stated = getattr(exc, "refusal", None)
    return stated if isinstance(stated, dict) and stated.get("kind") in TITLES else {}


def refusal_of(exc: BaseException, llm: Any) -> Refusal | None:
    """The refusal of the service behind ``llm``; None for any other error."""
    identity = model_identity_for(llm)
    provider = identity.provider or ""
    kind = refusal_kind(exc, signed_in=provider in _SIGNED_IN)
    if not kind:
        return None
    known = provider in PROVIDERS or package_backend(provider) is not None
    stated = stated_refusal(exc)
    said, note = stated.get("said", ""), stated.get("note", "")
    if not stated and isinstance(exc, LLMNotConfiguredError):
        note = str(exc)
    elif not stated:
        said = own_words(exc)
    company = info(provider or identity.provider_name or type(llm).__name__)
    return Refusal(
        kind,
        company.name,
        provider,
        identity.model or "the model",
        said,
        (company.billing_page or company.key_page) if kind == "credit" else "",
        own=bool(provider) and not known,
        note=note,
        command=stated.get("command", ""),
    )


def refusal_kind(exc: BaseException, *, signed_in: bool = False) -> str:
    """The kind of a refusal, or ``""``; ``signed_in`` when no key is used."""
    if stated := stated_refusal(exc):
        return stated["kind"]
    if isinstance(exc, ResponseStreamError):
        if exc.context_overflow:
            return "context"
        if exc.code == "response_failed" and exc.__cause__ is not None:
            return refusal_kind(exc.__cause__, signed_in=signed_in)
        return "away" if passing_fault(exc) is not None else ""
    if isinstance(exc, UnusableResponseError):
        if exc.context_overflow:
            return "context"
        return "content" if exc.declined else ""
    if isinstance(exc, ForeignAnswerError) and exc.status_code is None:
        return "address"
    if isinstance(exc, MediaReferenceError):
        return ""
    if isinstance(exc, LLMNotConfiguredError):
        return "sign_in" if signed_in else ""
    status = getattr(exc, "status_code", None)
    said = provider_error_text(exc).lower()
    if _has(said, REGION):
        return "region"
    if _has(said, SPENT):
        return "limit"
    if status == 402 or _has(said, NO_CREDIT):
        return "credit"
    if declined_by_error(exc, "") is not None or _has(said, _FLAGGED):
        return "content"
    kind = classify_openai_error(exc)
    if kind is ErrorClass.OVERFLOW:
        return "context"
    if kind is ErrorClass.CONTENT:
        return "picture" if "image" in said else "size"
    if kind is ErrorClass.OVERSIZE:
        return "size"
    if status == 401 or _has(said, BAD_KEY):
        return "sign_in" if signed_in else "key"
    if kind is ErrorClass.RATE_LIMIT:
        return "busy"
    page = isinstance(getattr(exc, "body", None), str)
    if status in (404, 405) and (page or "model" not in said):
        return "model" if _has(said, NO_MODEL) and not page else "address"
    if status == 403 and not page or status and _has(said, NO_MODEL):
        return "model"
    if status == 404:
        return "model"
    if kind is ErrorClass.SERVER or passing_fault(exc) is not None:
        return "away"
    return "refused" if isinstance(status, int) else ""


def _has(said: str, marks: tuple[str, ...]) -> bool:
    return any(mark in said for mark in marks)


__all__ = [
    "BAD_KEY",
    "NO_MODEL",
    "REGION",
    "TITLES",
    "Refusal",
    "refusal_kind",
    "refusal_of",
    "stated_refusal",
    "told_apart",
]
