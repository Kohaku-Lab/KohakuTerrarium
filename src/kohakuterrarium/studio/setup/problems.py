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
from kohakuterrarium.llm.endpoint import is_local_endpoint, is_this_computer
from kohakuterrarium.llm.profiles import companies as providers
from kohakuterrarium.llm.recovery.errors import NO_CREDIT, SPENT, provider_error_text
from kohakuterrarium.llm.recovery.outage import told_time
from kohakuterrarium.llm.recovery.refusal import (
    BAD_KEY,
    NO_MODEL,
    NO_TOOLS,
    REGION,
    stated_refusal,
)
from kohakuterrarium.core.config.words import translated
from kohakuterrarium.studio.setup.kept import kept_program
from kohakuterrarium.studio.setup.known_programs import PROGRAMS
from kohakuterrarium.studio.setup.known_servers import PORTS, START
from kohakuterrarium.studio.setup.texts import message, text

_DETAIL_LIMIT = 600
_DEFAULT_WAIT = 30
# A link to what a status code means in general, which httpx adds.
_MORE = re.compile(r"\s*For more information check: \S+")

_SECRETS = re.compile(
    r"\b(sk-[\w-]{6,}|AIza[\w-]{6,}|xai-[\w-]{6,}|eyJ[\w.-]{10,})|(?i:(?<=bearer )\S+)"
)

_NO_CREDIT = (*NO_CREDIT, "exceeded your current quota")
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
    """One failure as every screen shows it."""

    id: str
    values: dict[str, Any] = field(default_factory=dict)
    actions: tuple[dict[str, Any], ...] = ()
    detail: str = ""
    cause: str = "cause"

    def view(self, lang: str) -> dict[str, Any]:
        """Title, cause, actions and the raw text, in ``lang``."""
        return {
            "id": self.id,
            "title": message(f"problem.{self.id}.title", lang, **self.values),
            "cause": message(f"problem.{self.id}.{self.cause}", lang, **self.values),
            "actions": [_action_view(action, lang) for action in self.actions],
            "detail": translated(self.detail, lang),
        }


class SetupProblem(Exception):
    """Ends an attempt with a known :class:`Problem`."""

    def __init__(self, problem: Problem) -> None:
        super().__init__(problem.id)
        self.problem = problem


def action(name: str, **extra: Any) -> dict[str, Any]:
    """An action by its id with what a screen needs to carry it out.

    ``says`` names another text for its label.
    """
    return {"id": name, **extra}


def problem(name: str, *actions: Any, detail: str = "", **values: Any) -> SetupProblem:
    """A raisable problem; an action is an id or the result of :func:`action`."""
    ready = tuple(action(a) if isinstance(a, str) else a for a in actions)
    return SetupProblem(Problem(name, values, ready, detail))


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
) -> Problem:
    """The problem behind ``error``, which happened while talking to ``provider``."""
    if isinstance(error, SetupProblem):
        return error.problem
    chain = list(causes(error))
    told = (e for e in chain if not isinstance(e, asyncio.CancelledError))
    raw = " ".join(dict.fromkeys(map(provider_error_text, told))).strip()
    raw = _MORE.sub("", raw)
    detail = without_secrets(raw or type(error).__name__, *secrets)
    found = _name(chain, raw.lower(), base_url, bool(model), signed_in)
    known = providers.info(provider)
    host = _host(base_url) or known.name
    values: dict[str, Any] = {}
    cause = "cause"
    match found:
        case "key_rejected":
            values = {"provider": known.name}
            actions = ["edit_key", *_page("key_page", known.key_page), "other_way"]
        case "sign_in_expired":
            actions = ["new_code", "other_way"]
        case "signed_out":
            command = next(s["command"] for s in map(stated_refusal, chain) if s)
            values = {"program": known.name}
            actions = sign_in_actions(provider, command)
        case "program_failed":
            values = {"program": known.name}
            actions = program_actions(provider)
        case "limit_used":
            values = {"provider": known.name, "until": _until(chain)}
            cause = "cause_until" if values["until"] else "cause"
            actions = ["retry", "other_way"]
        case "no_credit":
            values = {"provider": known.name}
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
            cause = f"cause_{server}" if server else "cause"
            start = START.get(server)
            ways = [action("copy_command", command=start)] if start else []
            actions = ["retry", *ways, "edit_address", "other_way"]
            detail = ""
        case "model_unavailable":
            values = {"model": model}
            actions = ["choose_model", "other_way"]
        case "region" | "service_down":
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
    return Problem(found, values, ready, detail, cause)


def _name(
    chain: list[BaseException],
    raw: str,
    base_url: str,
    asked_model: bool,
    signed_in: bool,
) -> str:
    status = next((s for s in map(_status, chain) if s), 0)
    if any(isinstance(e, ConfigError) for e in chain):
        return "config_damaged"
    if any(isinstance(e, NothingAnswers) for e in chain):
        return "server_down"
    if stated := next(filter(None, map(stated_refusal, chain)), None):
        if stated["kind"] == "sign_in":
            return "signed_out" if stated.get("command") else "sign_in_expired"
        if named := _STATED.get(stated["kind"]):
            return named
    if any(isinstance(e, LLMNotConfiguredError) for e in chain):
        return "sign_in_expired" if signed_in else "key_rejected"
    if any(isinstance(e, UnusableResponseError) for e in chain):
        return "no_text"
    if _has(raw, REGION):
        return "region"
    if _has(raw, SPENT):
        return "limit_used"
    if status == 402 or _has(raw, _NO_CREDIT):
        return "no_credit"
    if status == 429:
        return "rate_limited"
    if status in (401, 403) or _has(raw, BAD_KEY):
        return "sign_in_expired" if signed_in else "key_rejected"
    if asked_model and (status == 404 or (status and _has(raw, NO_MODEL))):
        return "model_unavailable"
    if status >= 500:
        return "service_down"
    if status:
        return "unknown"
    return _transport(chain, raw, base_url, asked_model)


def _transport(
    chain: list[BaseException], raw: str, base_url: str, asked_model: bool
) -> str:
    way = next(filter(None, map(way_of, chain)), None)
    if way is not None and (known := _IN_THE_WAY.get(way.kind)):
        return known
    names = " ".join(type(e).__name__ for e in chain)
    if any(isinstance(e, ssl.SSLError) for e in chain) or "certificate" in raw:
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
    return [action("copy_command", command=command), "retry", "other_way"]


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
    "without_secrets",
]
