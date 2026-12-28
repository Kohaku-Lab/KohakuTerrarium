"""Turns a failure during setup into what happened, why, and what can be done."""

import asyncio
import re
import socket
import ssl
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.errors import (
    ConfigError,
    LLMNotConfiguredError,
    UnusableResponseError,
)
from kohakuterrarium.launcher.outside.proxies import SOMEWHERE, known_proxy
from kohakuterrarium.launcher.outside.told import (
    NOT_ALLOWED,
    PROXY,
    PROXY_SIGN_IN,
    UNTRUSTED,
    shown,
    way_of,
)
from kohakuterrarium.llm.discovery.discovery import NothingAnswers
from kohakuterrarium.llm.endpoint import is_local_endpoint, is_near, is_this_computer
from kohakuterrarium.llm.profiles import companies as providers
from kohakuterrarium.llm.recovery.errors import (
    NO_CREDIT,
    SPENT,
    own_words,
    provider_error_text,
    said_words,
)
from kohakuterrarium.llm.recovery.outage import told_time
from kohakuterrarium.llm.recovery.refusal import (
    BAD_KEY,
    NO_ACCESS,
    NO_MODEL,
    NO_TOOLS,
    REGION,
    stated_refusal,
)
from kohakuterrarium.core.config.words import translated
from kohakuterrarium.studio.setup.kept import kept_program
from kohakuterrarium.studio.setup.known_programs import PROGRAMS
from kohakuterrarium.studio.setup.known_servers import PORTS, START
from kohakuterrarium.studio.setup.texts import language, message, text
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.platform.container import in_container

httpx = deferred_module("httpx")

_DETAIL_LIMIT = 600
_DEFAULT_WAIT = 30
# A link to what a status code means in general, which httpx adds.
_MORE = re.compile(r"\s*For more information check: \S+")

_SECRETS = re.compile(
    r"\b(sk-[\w-]{6,}|AIza[\w-]{6,}|xai-[\w-]{6,}|eyJ[\w.-]{10,})|(?i:(?<=bearer )\S+)"
)

_NO_CREDIT = (*NO_CREDIT, "exceeded your current quota")
# A program tells the end of an allowance in words alone.
_SPENT_IN_WORDS = ("resource_exhausted", "quota exceeded", "quota reached")
# What TLS finds at a port that speaks plain HTTP.
_PLAIN_HTTP = ("wrong_version_number", "record_layer_failure", "[ssl: http_request]")
# A connection that was there, and on which nobody answered the greeting of TLS.
_NO_TLS_ANSWER = (ssl.SSLEOFError, ssl.SSLWantReadError, ConnectionResetError)
# Companies whose subscription does not pay for what an API key uses.
_PAID_APART = ("openai", "anthropic")
# The problem behind what an error of a package states about itself.
_STATED = {
    "expired": "sign_in_expired",
    "program": "program_failed",
    "key": "key_rejected",
    "credit": "no_credit",
    "limit": "limit_used",
    "busy": "rate_limited",
    "model": "model_unavailable",
    "region": "region",
}


_IN_THE_WAY = {
    UNTRUSTED: "tls",
    PROXY: "proxy_refused",
    PROXY_SIGN_IN: "proxy_sign_in",
    NOT_ALLOWED: "not_allowed",
}


@dataclass(frozen=True)
class Problem:
    """One failure as every screen shows it; ``said`` is what the service wrote.

    ``by_http``: https was asked and no certificate came, so the server may speak http.
    """

    id: str
    values: dict[str, Any] = field(default_factory=dict)
    actions: tuple[dict[str, Any], ...] = ()
    detail: str = ""
    cause: str = "cause"
    said: str = ""
    by_http: bool = False

    def view(self, lang: str) -> dict[str, Any]:
        """Title, cause, the words of the service, actions and the raw text, in ``lang``.

        ``step`` is one that only says what comes next.
        """
        return {
            "id": self.id,
            "step": self.id == "signed_out",
            "title": message(f"problem.{self.id}.title", lang, **self.values),
            "cause": message(f"problem.{self.id}.{self.cause}", lang, **self.values),
            "actions": [_action_view(action, lang) for action in self.actions],
            "said": (
                message("problem.said", lang, said=self.said) if self.said else None
            ),
            "detail": translated(self.detail, lang),
        }


class SetupProblem(Exception):
    """Ends an attempt with a known :class:`Problem`."""

    def __init__(self, problem: Problem) -> None:
        super().__init__(problem.id)
        self.problem = problem


def action(name: str, **extra: Any) -> dict[str, Any]:
    """An action by its id with what a screen needs to carry it out.

    ``says`` names another text for its label, and ``set`` holds fields of the
    :class:`ConnectRequest` that carries it out.
    """
    return {"id": name, **extra}


def problem(
    name: str, *actions: Any, detail: str = "", cause: str = "cause", **values: Any
) -> SetupProblem:
    """A raisable problem; an action is an id or the result of :func:`action`."""
    ready = tuple(action(a) if isinstance(a, str) else a for a in actions)
    return SetupProblem(Problem(name, values, ready, detail, cause))


def without_secrets(raw: str, *secrets: str) -> str:
    """``raw`` shortened, with every key and token in it blanked."""
    for secret in secrets:
        if secret:
            raw = raw.replace(secret, "***")
    return _SECRETS.sub("***", raw)[:_DETAIL_LIMIT]


def explain(
    error: BaseException,
    *,
    provider: str,
    base_url: str = "",
    model: str = "",
    secrets: tuple[str, ...] = (),
    seconds: int = 20,
    signed_in: bool = False,
    fresh: bool = False,
) -> Problem:
    """The problem behind ``error``, which happened while talking to ``provider``.

    ``fresh`` is a sign-in of a moment ago, which cannot have run out.
    """
    if isinstance(error, SetupProblem):
        return error.problem
    chain = list(causes(error))
    told = (e for e in chain if not isinstance(e, asyncio.CancelledError))
    raw = " ".join(dict.fromkeys(map(provider_error_text, told))).strip()
    raw = _MORE.sub("", raw)
    said = without_secrets(_said(chain), *secrets)
    detail = "" if said else without_secrets(raw or type(error).__name__, *secrets)
    if not _is_page(chain):
        raw = " ".join([raw, *map(_text, chain)])
    found = _name(chain, raw.lower(), base_url, bool(model), signed_in, fresh)
    known = providers.info(provider)
    host = _host(base_url) or known.name
    values: dict[str, Any] = {}
    cause = "cause"
    match found:
        case "key_rejected":
            values = {"provider": known.name}
            actions = ["edit_key", *_page("key_page", known.key_page), "other_way"]
        case "sign_in_expired":
            actions = [action("new_code", says="sign_in_again"), "other_way"]
        case "no_access":
            values = {"provider": known.name}
            actions = [action("new_code", says="other_account")]
            actions += ["choose_model"] if model else []
            actions += ["other_way"]
            if program := PROGRAMS.get(provider):
                values["command"], cause = program.sign_in, "cause_program"
                actions = sign_in_actions(provider, program.sign_in)
        case "key_limited":
            values = {"provider": known.name}
            actions = [
                *_page("key_page", known.key_page),
                action("edit_key", says="other_key"),
                *(["choose_model"] if model else []),
                "retry",
                "other_way",
            ]
        case "signed_out":
            command = next(s["command"] for s in map(stated_refusal, chain) if s)
            return signed_out(provider, known.name, command)
        case "program_failed":
            values = {"program": known.name}
            actions = program_actions(provider)
        case "limit_used":
            values = {"provider": known.name, "until": _until(chain)}
            cause = "cause_until" if values["until"] else "cause"
            actions = ["retry", "other_way"]
        case "no_credit":
            values = {"provider": known.name}
            cause = "cause_apart" if provider in _PAID_APART else "cause"
            page = known.billing_page or known.key_page
            actions = [*_page("billing_page", page), "retry", "other_way"]
        case "rate_limited":
            values = {"provider": known.name, "seconds": _wait_seconds(chain)}
            actions = ["retry", "other_way"]
        case "unreachable":
            proxy = _proxy(base_url)
            values = {"host": host, "proxy": proxy}
            cause = "cause_proxy" if proxy else "cause"
            actions = ["retry", _explained("set_proxy"), "other_way", "demo"]
        case "kept_out" | "region":
            proxy = _proxy(base_url)
            values = {"provider": host, "proxy": proxy}
            cause = "cause_proxy" if proxy else "cause"
            first = [] if proxy else [_explained("set_proxy")]
            actions = [*first, "retry", "other_way"]
        case "no_https":
            values = {"host": host}
            actions = ["edit_address", "other_way"]
            detail = ""
        case "proxy_sign_in" | "proxy_refused":
            values = {"host": host, "proxy": _proxy(base_url)}
            actions = [_explained(found.replace("_refused", "")), "retry", "other_way"]
        case "not_allowed":
            way = next(filter(None, map(way_of, chain)))
            values = {"host": host, "address": way.host}
            actions = ["retry", "other_way"]
        case "tls":
            values = {"host": host}
            actions = [_explained("certificate"), "retry", "other_way"]
        case "server_down":
            values = {"host": host}
            server = _server(provider, base_url)
            if in_container() and is_this_computer(base_url):
                server = "container"
            cause = f"cause_{server}" if server else "cause"
            start = START.get(server)
            ways = [action("copy_command", command=start)] if start else []
            actions = ["retry", *ways, "edit_address", "other_way"]
            if server == "container":
                actions = ["edit_address", "retry", "other_way"]
            detail = ""
        case "model_unavailable":
            values = {"model": model}
            actions = ["choose_model", "other_way"]
        case "service_down" | "refused":
            values = {"provider": known.name}
            actions = ["retry", "other_way"]
        case "no_answer":
            values = {"model": model or known.name, "seconds": seconds}
            actions = ["retry", "choose_model", "other_way"]
        case "no_text":
            values = {"model": model or known.name}
            actions = ["retry", "choose_model", "other_way"]
        case "config_damaged":
            values = {"file": "llm_profiles.yaml"}
            actions = ["open_settings_file", "retry"]
        case _:
            actions = ["retry", "other_way"]
    ready = tuple(action(a) if isinstance(a, str) else a for a in actions)
    by_http = found == "no_https" or (found == "tls" and not _is_untrusted(chain, raw))
    return Problem(found, values, ready, detail, cause, said, by_http)


def _name(
    chain: list[BaseException],
    raw: str,
    base_url: str,
    asked_model: bool,
    signed_in: bool,
    fresh: bool,
) -> str:
    status = next((s for s in map(_status, chain) if s), 0)
    if any(isinstance(e, ConfigError) for e in chain):
        return "config_damaged"
    if any(isinstance(e, NothingAnswers) for e in chain):
        return "server_down"
    if stated := next(filter(None, map(stated_refusal, chain)), None):
        if stated["kind"] == "sign_in":
            return "signed_out" if stated.get("command") else "sign_in_expired"
        if stated["kind"] != "credit" or not _has(raw, NO_ACCESS):
            if named := _STATED.get(stated["kind"]):
                return named
    if any(isinstance(e, LLMNotConfiguredError) for e in chain):
        return "sign_in_expired" if signed_in else "key_rejected"
    if any(isinstance(e, UnusableResponseError) for e in chain):
        return "no_text"
    if _has(raw, REGION):
        return "region"
    if _has(raw, NO_ACCESS):
        return "no_access" if signed_in or not status else "key_limited"
    if _has(raw, SPENT) or (not status and _has(raw, _SPENT_IN_WORDS)):
        return "limit_used"
    if status == 402 or _has(raw, _NO_CREDIT):
        return "no_credit"
    if status == 429:
        return "rate_limited"
    if status == 403 and _is_page(chain):
        return "kept_out"
    if status == 401 or _has(raw, BAD_KEY):
        if fresh:
            return "no_access"
        return "sign_in_expired" if signed_in else "key_rejected"
    if asked_model and (status == 404 or (status and _has(raw, NO_MODEL))):
        return "model_unavailable"
    if status == 403:
        return "no_access" if signed_in else "key_limited"
    if status >= 500:
        return "service_down"
    if status or any(getattr(e, "said", "") for e in chain):
        return "refused"
    return _transport(chain, raw, base_url, asked_model)


def _transport(
    chain: list[BaseException], raw: str, base_url: str, asked_model: bool
) -> str:
    if _has(raw, _PLAIN_HTTP):
        return "no_https"
    way = next(filter(None, map(way_of, chain)), None)
    if way is not None and (known := _IN_THE_WAY.get(way.kind)):
        return known
    names = " ".join(type(e).__name__ for e in chain)
    unanswered = any(map(_is_no_tls_answer, chain))
    connecting = "ConnectError" in names or "ConnectTimeout" in names
    if unanswered and connecting and base_url.startswith("https:"):
        if is_near(base_url):
            return "no_https"
    faults = (e for e in chain if not _is_no_tls_answer(e))
    if any(isinstance(e, ssl.SSLError) for e in faults) or _is_untrusted(chain, raw):
        return "tls"
    refused = (
        any(isinstance(e, (ConnectionError, socket.gaierror)) for e in chain)
        or "ConnectError" in names
    )
    if refused or "ConnectTimeout" in names:
        return "server_down" if is_local_endpoint(base_url) else "unreachable"
    if "Timeout" in names:
        return "no_answer" if asked_model else "unreachable"
    if "APIConnectionError" in names or "NetworkError" in names:
        return "server_down" if is_local_endpoint(base_url) else "unreachable"
    return "unknown"


def _is_no_tls_answer(error: BaseException) -> bool:
    """Whether ``error`` of a greeting of TLS blames nothing that the other side said.

    Python loses the reason of an ``SSLError`` when its garbage collector runs between
    the greeting and the look at the reason.
    """
    if isinstance(error, ssl.SSLError) and not getattr(error, "reason", None):
        return not isinstance(error, ssl.SSLCertVerificationError)
    return isinstance(error, _NO_TLS_ANSWER)


def _is_untrusted(chain: list[BaseException], raw: str) -> bool:
    """Whether a certificate came, and is what the connection failed for."""
    way = next(filter(None, map(way_of, chain)), None)
    return (
        (way is not None and way.kind == UNTRUSTED)
        or any(isinstance(e, ssl.SSLCertVerificationError) for e in chain)
        or "certificate" in raw.lower()
    )


def cannot_call_tools(error: BaseException) -> bool:
    """Whether a request failed because the model, or its server, takes no tools."""
    return _has(provider_error_text(error).lower(), NO_TOOLS)


def causes(error: BaseException) -> Iterator[BaseException]:
    """``error`` and everything behind it."""
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def _status(error: BaseException) -> int:
    response = getattr(error, "response", None)
    for value in (
        getattr(error, "status_code", None),
        getattr(response, "status_code", None),
    ):
        if isinstance(value, int):
            return value
    return 0


def _is_page(chain: list[BaseException]) -> bool:
    """Whether a web page came in place of an answer."""
    return any(_text(error).lstrip()[:1] == "<" for error in chain)


def _text(error: BaseException) -> str:
    """The answer behind ``error`` as it came, empty without one."""
    try:
        text = getattr(getattr(error, "response", None), "text", "")
    except httpx.StreamError:
        text = getattr(error, "body", "")
    return text if isinstance(text, str) else ""


def _said(chain: list[BaseException]) -> str:
    """What the service wrote, in one line; empty when nothing came from it."""
    for error in chain:
        if isinstance(told := getattr(error, "said", ""), str) and told:
            return said_words(told)
        if status := _status(error):
            words = own_words(error)
            # httpx itself says no more than the status.
            unsaid = isinstance(error, httpx.HTTPStatusError) and words == said_words(
                str(error)
            )
            if unsaid or _is_page([error]):
                words = said_words(_text(error)) or words
            words = words or said_words(_text(error))
            return f"HTTP {status} · {words}" if words else f"HTTP {status}"
    stated = next(filter(None, map(stated_refusal, chain)), {})
    return said_words(stated.get("said", ""))


def _wait_seconds(chain: list[BaseException]) -> int:
    for error in chain:
        headers = getattr(getattr(error, "response", None), "headers", None) or {}
        try:
            return max(1, round(float(headers.get("retry-after"))))
        except (TypeError, ValueError):
            continue
    return _DEFAULT_WAIT


def _until(chain: list[BaseException]) -> str:
    """When the service said that it answers again, in the time of this computer."""
    times = (told_time(error, time.time()) for error in chain)
    until = next(filter(None, times), None)
    return f"{datetime.fromtimestamp(until):%Y-%m-%d %H:%M}" if until else ""


def program_actions(provider: str) -> list[Any]:
    """What helps when the program of ``provider`` is missing, too old or broken."""
    program = PROGRAMS.get(provider)
    if program is None or kept_program(program):
        return ["retry", "other_way"]
    update = action("copy_command", command=program.update, says="update_command")
    return [action("program_page", url=program.page), update, "retry", "other_way"]


def sign_in_actions(provider: str, command: str) -> list[Any]:
    """What helps when the program of ``provider`` has no login: ``command`` in a
    terminal, or the list where KT asks for it itself."""
    program = PROGRAMS.get(provider)
    if program is not None and kept_program(program):
        return [action("sign_in_here", says="sign_in"), "other_way"]
    done = action("retry", says="signed_in_now")
    return [action("copy_command", command=command), done, "other_way"]


def signed_out(provider: str, name: str, command: str) -> Problem:
    """The sign-in to a program is what comes next, and no failure: one sentence that
    says where, without the words of the program."""
    program = PROGRAMS.get(provider)
    here = program is not None and kept_program(program) is not None
    ready = sign_in_actions(provider, command)
    ways = tuple(action(a) if isinstance(a, str) else a for a in ready)
    values = {"program": name, "command": command}
    return Problem("signed_out", values, ways, "", "cause_here" if here else "cause")


def _has(raw: str, markers: tuple[str, ...]) -> bool:
    return any(marker in raw for marker in markers)


def _server(provider: str, base_url: str) -> str:
    """What has to be started at ``base_url``: a program setup knows, ``remote`` for
    a server on another computer, or empty."""
    if not is_this_computer(base_url):
        return "remote"
    server = provider if provider in START else PORTS.get(urlsplit(base_url).port)
    return server or ""


def _host(base_url: str) -> str:
    return base_url.split("://")[-1].split("/")[0].rsplit("@", 1)[-1]


def _proxy(base_url: str) -> str:
    return shown(known_proxy(base_url or SOMEWHERE) or "")


def _page(name: str, url: str) -> list[dict[str, Any]]:
    return [action(name, url=url)] if url else []


def _explained(name: str) -> dict[str, Any]:
    return action(name, explain=f"action.{name}.text")


def _action_view(entry: dict[str, Any], lang: str) -> dict[str, Any]:
    values = entry.get("values", {})
    shown = {k: v for k, v in entry.items() if k not in ("explain", "says")}
    shown["label"] = text(f"action.{entry.get('says', entry['id'])}", lang, **values)
    if companies := entry.get("providers"):
        shown["providers"] = [
            {**one, "name": providers.name_in(one["name"], language(lang))}
            for one in companies
        ]
    if key := entry.get("explain"):
        shown["text"] = text(key, lang)
    return shown


__all__ = [
    "Problem",
    "SetupProblem",
    "action",
    "cannot_call_tools",
    "causes",
    "explain",
    "problem",
    "program_actions",
    "sign_in_actions",
    "signed_out",
    "without_secrets",
]
