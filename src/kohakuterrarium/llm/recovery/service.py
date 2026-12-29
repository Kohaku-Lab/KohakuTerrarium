"""What it means when a service other than the creature's model says no.

:func:`service_refusal` names the :class:`Refusal` behind an error of a tool or of an
embedding, and :func:`told_of` writes the text of the error for the model and the user.
"""

import asyncio
import ssl
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.profiles.companies import PROVIDERS, info
from kohakuterrarium.llm.recovery.errors import own_words
from kohakuterrarium.llm.recovery.refusal import refusal_kind, stated_refusal
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.outside.refused import refusal_by
from kohakuterrarium.utils.refusal import Refusal

if TYPE_CHECKING:
    from httpx import Response

httpx = deferred_module("httpx")

# Only the user can end these; asking again is refused again.
_FOR_THE_USER = frozenset(
    {
        "key",
        "sign_in",
        "expired",
        "no_key",
        "no_sign_in",
        "denied",
        "credit",
        "limit",
        "region",
        "model",
    }
)
_TELL_USER = "Only the user can change that: say so instead of asking again."
# Kinds whose sentence is about a conversation or an address of a model.
_ELSEWHERE = {"context": "size", "picture": "refused", "address": "refused"}


class ServiceAnswer(RuntimeError):
    """An answer that says no: its HTTP ``status_code`` and its ``body``."""

    def __init__(self, status_code: int | None, body: Any = None) -> None:
        super().__init__(f"HTTP {status_code}" if status_code else str(body or ""))
        self.status_code = status_code
        self.body = body
        self.response: "Response | None" = None


def answer_of(response: "Response") -> ServiceAnswer:
    """The refusal in an HTTP answer, with its body parsed when it is JSON."""
    try:
        body = response.json()
    except httpx.ResponseNotRead:
        body = None
    except ValueError:
        body = response.text
    answer = ServiceAnswer(response.status_code, body)
    # Its headers may say when to ask again.
    answer.response = response
    return answer


def service_refusal(
    exc: BaseException,
    service: str,
    provider: str = "",
    *,
    model: str = "",
    signed_in: bool = False,
    own: bool = False,
) -> Refusal | None:
    """The refusal of ``service`` behind ``exc`` or one of its causes, else None.

    ``provider`` is its name in the settings, and ``signed_in`` says that it is used
    with a sign-in and not with a key.
    """
    names = {"provider": provider, "model": model, "own": own}
    for cause in _chain(exc):
        if stated := stated_refusal(cause):
            return Refusal.of({**names, **stated, "service": service})
        if way := getattr(cause, "way", None):
            return refusal_by(way, service, **names)
        if isinstance(cause, LLMNotConfiguredError):
            return Refusal("no_sign_in" if signed_in else "no_key", service, **names)
        if isinstance(
            cause, (httpx.TimeoutException, TimeoutError, asyncio.TimeoutError)
        ):
            return Refusal("away", service, **names)
        if isinstance(cause, httpx.LocalProtocolError):
            # The key has a character that no header may have; the message repeats it.
            return Refusal("key", service, **names)
        if isinstance(cause, (httpx.TransportError, ConnectionError, ssl.SSLError)):
            return Refusal("unreached", service, **names, said=own_words(cause))
        if isinstance(cause, httpx.HTTPStatusError):
            cause = answer_of(cause.response)
        if not isinstance(getattr(cause, "status_code", None), int):
            continue
        kind = refusal_kind(cause, signed_in=signed_in)
        kind = _ELSEWHERE.get(kind, kind)
        if kind == "model" and not model:
            kind = "refused"
        if kind:
            page = _account_page(provider) if kind == "credit" else ""
            said = own_words(ServiceAnswer(cause.status_code, _body(cause)))
            if said == f"HTTP {cause.status_code}" and kind != "refused":
                said = ""
            return Refusal(kind, service, **names, said=said, page=page)
    return None


def told_of(refusal: Refusal | None, exc: BaseException) -> str:
    """The error text of ``refusal``; that of ``exc`` when there is none."""
    if refusal is None:
        return str(exc) or type(exc).__name__
    advice = [_TELL_USER] if refusal.kind in _FOR_THE_USER else []
    return "\n".join([refusal.plain(), *advice])


def _body(exc: BaseException) -> Any:
    return getattr(exc, "body", None)


def _account_page(provider: str) -> str:
    known = PROVIDERS.get(provider) or info(provider)
    return known.billing_page or known.key_page


def _chain(exc: BaseException) -> list[BaseException]:
    chain: list[BaseException] = []
    current: BaseException | None = exc
    while current is not None and current not in chain:
        chain.append(current)
        current = current.__cause__ or current.__context__
    return chain


__all__ = ["ServiceAnswer", "answer_of", "service_refusal", "told_of"]
