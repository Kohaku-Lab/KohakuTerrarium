"""The address of a model server, as people type it."""

import re
from urllib.parse import urlsplit

from kohakuterrarium.llm.endpoint import is_local_endpoint
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.studio.setup.problems import problem

_ENDPOINTS = ("/chat/completions", "/completions", "/responses", "/models")
_ANTHROPIC = ("/v1/messages", "/v1/models", "/messages", "/v1")
_NEAR_NAMES = (".local", ".lan", ".internal", ".home.arpa")

# Stored for a server that asks for no key, because every client sends one.
NO_KEY = "not-needed"


def api_of(address: str) -> str:
    """The kind of API that ``address`` names itself."""
    path = address.strip().rstrip("/").lower()
    if path.endswith("/responses"):
        return "responses"
    named = re.search(r"//api\.anthropic\.com|/anthropic(/|$)|/messages$", path)
    return "anthropic" if named else "openai"


def is_near(address: str) -> bool:
    """Whether ``address`` is on this computer or in its network."""
    text = address.strip()
    text = text if "://" in text else f"http://{text}"
    try:
        host = urlsplit(text).hostname or ""
    except ValueError:
        return False
    named = "." not in host or host.endswith(_NEAR_NAMES)
    return is_local_endpoint(text) or (":" not in host and named)


def normalize(address: str, api: str = "openai") -> str:
    """The base URL behind ``address`` for a client of ``api``.

    Raises:
        SetupProblem: It is no web address, or it carries a login.
    """
    text = address.strip().rstrip("/")
    if "://" not in text:
        text = f"{'http' if is_near(text) else 'https'}://{text}"
    try:
        url = urlsplit(text)
        usable = bool(url.scheme in ("http", "https") and url.hostname)
        usable = usable and not (url.username or url.query or url.fragment)
        url.port
    except ValueError:
        usable = False
    if not usable or re.search(r"\s", text):
        raise problem("address_invalid", "edit_address", "other_way")
    path = url.path
    if api == "anthropic":
        # Its client adds the version itself.
        ending = next((e for e in _ANTHROPIC if path.endswith(e)), "")
        return f"{url.scheme}://{url.netloc}{path.removesuffix(ending)}"
    for ending in _ENDPOINTS:
        path = path.removesuffix(ending)
    return f"{url.scheme}://{url.netloc}{path or '/v1'}"


def backend_for(base_url: str, name: str = "", kind: str = "openai") -> LLMBackend:
    """The configured provider at ``base_url``, or a new one named after it."""
    known = load_backends()
    for backend in known.values():
        same = (backend.base_url or "").rstrip("/") == base_url
        if same and backend.backend_type == kind:
            return backend
    host = urlsplit(base_url).hostname or "server"
    host = host.lower()
    shown = f"server-{host}" if is_near(base_url) else host.removeprefix("api.")
    wanted = name or re.sub(r"[^a-z0-9]+", "-", shown).strip("-")
    free = wanted
    number = 2
    while free in known:
        free = f"{wanted}-{number}"
        number += 1
    return LLMBackend(name=free, backend_type=kind, base_url=base_url)


__all__ = ["NO_KEY", "api_of", "backend_for", "is_near", "normalize"]
