"""The address of a model server, as people type it."""

import re
from urllib.parse import urlsplit

from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.studio.setup.problems import problem

_ENDPOINTS = ("/chat/completions", "/completions", "/responses", "/models")

# Stored for a server that asks for no key, because every client sends one.
NO_KEY = "not-needed"


def normalize(address: str) -> str:
    """The base URL behind ``address``.

    Raises:
        SetupProblem: It is no web address, or it carries a login.
    """
    text = address.strip().rstrip("/")
    if "://" not in text:
        text = f"http://{text}"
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
    for ending in _ENDPOINTS:
        path = path.removesuffix(ending)
    return f"{url.scheme}://{url.netloc}{path or '/v1'}"


def backend_for(base_url: str, name: str = "") -> LLMBackend:
    """The configured provider at ``base_url``, or a new one named after it."""
    known = load_backends()
    for backend in known.values():
        if (backend.base_url or "").rstrip("/") == base_url:
            return backend
    host = urlsplit(base_url).hostname or "server"
    wanted = name or re.sub(r"[^a-z0-9]+", "-", f"server-{host.lower()}").strip("-")
    free = wanted
    number = 2
    while free in known:
        free = f"{wanted}-{number}"
        number += 1
    return LLMBackend(name=free, backend_type="openai", base_url=base_url)


__all__ = ["NO_KEY", "backend_for", "normalize"]
