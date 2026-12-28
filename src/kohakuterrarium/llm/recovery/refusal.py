"""What it means when the service of a model says no, for everybody who tells it.

:func:`refusal_of` gives the :class:`Refusal` behind an error: one of the kinds of
``utils.refusal`` that a model's service has, whose sentences clients translate, and
the service's own words. An error of a package says it itself with a dict
``refusal``; see :func:`stated_refusal`.
"""

from typing import Any

from kohakuterrarium.errors import (
    ForeignAnswerError,
    LLMNotConfiguredError,
    MediaReferenceError,
    ResponseStreamError,
    UnreadableAnswerError,
    UnusableResponseError,
)
from kohakuterrarium.launcher.outside.told import NOT_ALLOWED, UNREACHED, way_of
from kohakuterrarium.llm.profiles.backend_registry import package_backend
from kohakuterrarium.llm.profiles.companies import PROVIDERS, info
from kohakuterrarium.llm.profiles.service_name import service_name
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
from kohakuterrarium.utils.outside.refused import refusal_by
from kohakuterrarium.utils.refusal import OF_A_MODEL, Refusal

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
    "unknown model",
    "model not exist",
    "try pulling it",
)
# The model, or the server that runs it, calls no tools.
NO_TOOLS = (
    "does not support tool",
    "does not support function",
    "support tool use",
    "requires --jinja",
    "--enable-auto-tool-choice",
    "tool calling is not supported",
    "tools are not supported",
    "tools is not supported",
    "function calling is not supported",
    "function calling is not enabled",
)
REGION = (
    "unsupported_country",
    "territory not supported",
    "user location is not supported",
    "not available in your",
)
# The key or the account is known, and this is not in its rights.
NO_ACCESS = (
    "insufficient permissions",
    "missing scopes",
    "deactivated_workspace",
    "not eligible",
    "not allowed for this organization",
)
_FLAGGED = (
    "invalid_prompt",
    "flagged",
    "requires moderation",
    "content management policy",
    "content_policy",
    "usage policy",
    "moderation_blocked",
    "safety system",
)
# Providers that KT uses with a sign-in and not with a key.
_SIGNED_IN = frozenset({"codex", "grok-subscription"})


# What a client library says when nothing came from the service.
_OF_THE_LIBRARY = ("Connection error.", "Request timed out.")


def stated_refusal(exc: BaseException) -> dict[str, str]:
    """What an error says about itself in its attribute ``refusal``; empty without one.

    The dict has a ``kind`` of ``OF_A_MODEL`` and may have ``said``, ``note`` and
    ``command`` of :class:`Refusal`.
    """
    stated = getattr(exc, "refusal", None)
    return (
        stated if isinstance(stated, dict) and stated.get("kind") in OF_A_MODEL else {}
    )


def refusal_of(exc: BaseException, llm: Any) -> Refusal | None:
    """The refusal of the service behind ``llm``; None for any other error."""
    identity = model_identity_for(llm)
    provider = identity.provider or ""
    kind = refusal_kind(exc, signed_in=provider in _SIGNED_IN)
    if not kind:
        return None
    known = provider in PROVIDERS or package_backend(provider) is not None
    own = bool(provider) and not known
    stated = stated_refusal(exc)
    said, note = stated.get("said", ""), stated.get("note", "")
    if not stated and isinstance(exc, LLMNotConfiguredError):
        note = str(exc)
    elif not stated:
        said = own_words(_unreadable(exc) or exc)
    service = service_name(llm)
    company = info(provider or identity.provider_name or "")
    way = way_of(exc)
    if way is not None and (kind == way.kind or kind == "away" and not own):
        return refusal_by(
            way, service, provider=provider, model=identity.model or "", own=own
        )
    return Refusal(
        kind,
        service,
        provider,
        identity.model or "the model",
        said if said not in _OF_THE_LIBRARY else "",
        (company.billing_page or company.key_page) if kind == "credit" else "",
        own=own,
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
    if (found := _unreadable(exc)) is not None:
        # It may be the plain words of a refusal.
        return refusal_kind(Exception(found.body), signed_in=signed_in) or "unreadable"
    if isinstance(exc, LLMNotConfiguredError):
        return "sign_in" if signed_in else ""
    if (way := way_of(exc)) and way.kind != UNREACHED:
        return way.kind
    status = getattr(exc, "status_code", None)
    said = provider_error_text(exc).lower()
    if _has(said, REGION):
        return "region"
    if _has(said, NO_ACCESS):
        return "model"
    if _has(said, SPENT):
        return "limit"
    if status == 402 or _has(said, NO_CREDIT):
        return "credit"
    if declined_by_error(exc, "") is not None or _has(said, _FLAGGED):
        return "content"
    if _has(said, NO_TOOLS):
        return "tools"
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
    body = getattr(exc, "body", None)
    # Some servers send an error as a mere text; a page tells nothing of a model.
    page = isinstance(body, str) and ("model" not in said or body.lstrip()[:1] == "<")
    if status == 403 and page:
        return NOT_ALLOWED
    if status in (404, 405) and (page or "model" not in said):
        return "model" if _has(said, NO_MODEL) and not page else "address"
    if status == 403 or status and _has(said, NO_MODEL):
        return "model"
    if status == 404:
        return "model"
    if kind is ErrorClass.SERVER or passing_fault(exc) is not None:
        return "away"
    return "refused" if isinstance(status, int) else ""


def _unreadable(exc: BaseException) -> UnreadableAnswerError | None:
    """The part of an answer that could not be read, behind ``exc``."""
    found = exc if isinstance(exc, UnreadableAnswerError) else exc.__cause__
    return found if isinstance(found, UnreadableAnswerError) else None


def _has(said: str, marks: tuple[str, ...]) -> bool:
    return any(mark in said for mark in marks)


__all__ = [
    "BAD_KEY",
    "NO_ACCESS",
    "NO_MODEL",
    "NO_TOOLS",
    "REGION",
    "refusal_kind",
    "refusal_of",
    "stated_refusal",
]
