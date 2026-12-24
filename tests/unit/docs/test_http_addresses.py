"""Every server address the hand-written documentation names exists."""

import re
from collections.abc import Iterator

import pytest

from kohakuterrarium.api.app import create_app
from scripts.http_routes import routes_of
from tests.unit.cli.documented.reading import ROOT

_METHOD = r"(?:GET|POST|PUT|PATCH|DELETE|WS)"
_PATH = r"/(?:api|ws)/[\w\-./{}<>$:]*"
_NAMED = re.compile(rf"({_METHOD}(?:\s*[|/]\s*{_METHOD})*)\s+({_PATH})")
_BARE = re.compile(rf"(?<![\w.}}/])(?:https?://([\w.\-]+)(?::\d+)?)?({_PATH})")
_SHORT = re.compile(r"(\{\w+\})\s+(?:stands for|代表)\s+(/api/[\w\-./{}]+)")
_VARIABLE = re.compile(r"\{[^{}]*\}|<[^<>]*>|\$\w+")

# Written by scripts/http_routes.py, or a record of an earlier version.
_NOT_BY_HAND = re.compile(r"http-routes\.md$|release-notes-|module-layout-")
# Addresses of other companies.
_ELSEWHERE = ("openai.com", "z.ai")
# Routes a package brings itself.
_OF_PACKAGES = "/api/ext/"


def _pages() -> Iterator[tuple[str, str]]:
    for page in sorted((ROOT / "docs").rglob("*.md")):
        name = page.relative_to(ROOT).as_posix()
        if not _NOT_BY_HAND.search(name):
            yield name, page.read_text(encoding="utf-8")


def _written_out(text: str) -> str:
    """``text`` without code marks, its short forms replaced by their addresses."""
    text = text.replace("`", "").replace("\\|", "|")
    parts = re.split(r"\n(?=#)", text)
    short: dict[str, str] = {}
    for place, part in enumerate(parts):
        short |= {name: path.rstrip(".") for name, path in _SHORT.findall(part)}
        for name, path in short.items():
            part = re.sub(rf"{re.escape(name)}(?=[/\s,|、]|$)", path, part)
        parts[place] = part
    return "\n".join(parts)


def _tidy(path: str) -> str:
    """``path`` without the punctuation around it, up to an ellipsis."""
    path = path.split("...")[0]
    return re.match(r"(?:[^{}]|\{[^{}]*\})*", path)[0].rstrip("./<>:")


def _segments(path: str) -> tuple[str, ...]:
    return tuple(_VARIABLE.sub("{}", path).split("/"))


class _Server:
    """The addresses of the server, each as its segments with the methods."""

    def __init__(self) -> None:
        self.routes: dict[tuple[str, ...], set[str]] = {}
        for route in routes_of(create_app()):
            segments = _segments(_tidy(route.path))
            self.routes.setdefault(segments, set()).add(route.method)

    def methods(self, path: str, *, whole: bool = True) -> set[str]:
        """The methods at ``path``, or, not ``whole``, of all that begins with it."""
        asked = _segments(path)
        found = set()
        for route, methods in self.routes.items():
            if len(route) == len(asked) or (not whole and len(route) > len(asked)):
                if all(a == b or "{}" in (a, b) for a, b in zip(asked, route)):
                    found |= methods
        return found

    def lacks(self, text: str) -> list[str]:
        """The addresses in ``text`` that this server does not have."""
        text = _written_out(text)
        wrong = []
        for methods, path in _NAMED.findall(text):
            path = _tidy(path)
            if path.startswith(_OF_PACKAGES):
                continue
            absent = set(re.findall(_METHOD, methods)) - self.methods(path)
            wrong += [f"{method} {path}" for method in sorted(absent)]
        for host, path in _BARE.findall(_NAMED.sub(" ", text)):
            path = _tidy(path)
            if host.endswith(_ELSEWHERE) or path.endswith(".py"):
                continue
            if path.count("/") < 2 or f"{path}/".startswith(_OF_PACKAGES):
                continue
            if not self.methods(path, whole=False):
                wrong.append(path)
        return wrong


@pytest.fixture(scope="module")
def server() -> _Server:
    return _Server()


def test_every_address_in_the_documentation_exists(server):
    wrong = [
        f"{name}: {path}" for name, text in _pages() for path in server.lacks(text)
    ]
    assert wrong == []


def test_wrong_addresses_are_found(server):
    text = (
        "`{t}` stands for `/api/sessions/topology/{session_id}`.\n"
        "| `GET \\| PUT {t}/channels` | `POST {t}/nothing` |\n"
        "`DELETE /api/files/tree`, `/ws/terrariums/{id}`, `/api/sessions/...`\n"
        "curl http://localhost:8001/api/version -d x $KT/api/sessions/$S/end\n"
        "`GET /api/ext/<package>/items`, `/api/sessions/active`, `ws/pty.py`\n"
    )
    assert sorted(server.lacks(text)) == [
        "/api/version",
        "/ws/terrariums/{id}",
        "DELETE /api/files/tree",
        "POST /api/sessions/topology/{session_id}/nothing",
        "PUT /api/sessions/topology/{session_id}/channels",
    ]
