"""The HTTP reference names every route of the server, and no other."""

import re
from collections.abc import Iterable, Iterator

import pytest
from fastapi.routing import APIWebSocketRoute

from kohakuterrarium.api.app import create_app
from tests.unit.cli.documented.reading import ROOT

_METHOD = r"(?:GET|POST|PUT|PATCH|DELETE|WS)"
_ROUTE = re.compile(
    rf"(?<!\w)({_METHOD}(?:\s*[|/]\s*{_METHOD})*)\s+((?:/|\{{\w+\}})[\w\-./{{}}]*)"
)
_SHORT = re.compile(r"(\{\w+\})\s+(?:stands for|代表)\s+(/api/[\w\-./{}]+)")

# A second address and the one the reference describes; see "Second addresses".
_SECOND = (
    ("/api/configs/creatures", "/api/catalog/creatures-scan"),
    ("/api/configs/terrariums", "/api/catalog/terrariums-scan"),
    ("/api/configs", "/api/catalog"),
    ("/api/registry/remote", "/api/catalog/registry"),
    ("/api/registry/extensions", "/api/registry/extensions"),
    ("/api/registry", "/api/catalog/packages"),
    ("/api/studio/catalog", "/api/catalog/builtins"),
    ("/api/studio/module_schema", "/api/catalog/schema"),
    ("/api/studio/workspace/manifest/sync", "/api/catalog/manifest/sync"),
    ("/api/studio/creatures", "/api/catalog/creatures"),
    ("/api/studio/modules", "/api/catalog/modules"),
    ("/api/studio/skills", "/api/catalog/skills"),
    ("/api/studio/templates", "/api/catalog/templates"),
    ("/api/studio/validate", "/api/catalog/validate"),
    ("/api/studio/workspace", "/api/catalog/workspace"),
    ("/api/persistence/saved", "/api/sessions"),
    ("/api/persistence/artifacts", "/api/sessions"),
    ("/api/persistence/fork", "/api/sessions"),
    ("/api/persistence/history", "/api/sessions"),
    ("/api/persistence/resume", "/api/sessions"),
    ("/api/persistence/viewer", "/api/sessions"),
)

Route = tuple[str, str]


def _plain(path: str) -> str:
    """``path`` with every placeholder written the same way."""
    return re.sub(r"\{[^}]*\}", "{}", path).rstrip("/")


def _first(path: str) -> str:
    """The address the reference describes for ``path``."""
    for second, first in _SECOND:
        if path == second or path.startswith(second + "/"):
            return first + path[len(second) :]
    return path


def _sockets(routes: Iterable) -> Iterator[str]:
    for route in routes:
        if isinstance(route, APIWebSocketRoute):
            yield route.path
        elif (included := getattr(route, "original_router", None)) is not None:
            yield from _sockets(included.routes)


@pytest.fixture(scope="module")
def served() -> set[Route]:
    app = create_app()
    routes = {
        (method.upper(), _plain(path))
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    }
    return routes | {("WS", _plain(path)) for path in _sockets(app.routes)}


def _named(text: str) -> set[Route]:
    """The routes a reference page names, short forms written out."""
    text = text.replace("`", "").replace("\\|", "|")
    short: dict[str, str] = {}
    found = set()
    for line in re.split(r"\n(?=#)", text):
        short |= {name: full.rstrip(".") for name, full in _SHORT.findall(line)}
        for methods, path in _ROUTE.findall(line):
            for name, full in short.items():
                if path.startswith(name):
                    path = full + path[len(name) :]
            path = _plain(re.match(r"(?:[^{}]|\{[^{}]*\})*", path)[0].rstrip("."))
            found |= {(method, path) for method in re.findall(_METHOD, methods)}
    return {
        route for route in found if re.match(r"/(?:api/|ws/|healthz|readyz)", route[1])
    }


@pytest.mark.parametrize("language", ["en", "zh-TW", "zh-CN"])
def test_the_reference_and_the_server_agree(language, served):
    page = ROOT / "docs" / language / "reference" / "http.md"
    named = _named(page.read_text(encoding="utf-8"))
    missing = {
        route
        for route in served
        if route not in named and (route[0], _first(route[1])) not in named
    }
    assert sorted(missing) == [], "routes the reference does not name"
    assert sorted(named - served) == [], "routes the server does not have"


def test_a_second_address_answers_like_the_first(served):
    unlike = {
        (method, path)
        for method, path in served
        if (method, _first(path)) not in served
    }
    assert sorted(unlike) == []


def test_reading_a_page():
    page = (
        "## A\n`{base}` stands for\n`/api/a/{id}/b`.\n"
        "| `GET \\| PUT {base}/c`, `DELETE {base}` | x |\n"
        "### `GET` / `POST /api/d/{x}`\n`POST /api/e`, then `WS /ws/f`: g\n"
    )
    assert _named(page) == {
        ("GET", "/api/a/{}/b/c"),
        ("PUT", "/api/a/{}/b/c"),
        ("DELETE", "/api/a/{}/b"),
        ("GET", "/api/d/{}"),
        ("POST", "/api/d/{}"),
        ("POST", "/api/e"),
        ("WS", "/ws/f"),
    }
