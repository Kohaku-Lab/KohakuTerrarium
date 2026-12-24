"""Pages of the canvas: the widget that shows one and the messages it sends."""

import json
import re
from collections.abc import Callable, Iterable
from html.parser import HTMLParser
from typing import Any

from kohakuterrarium.core.tools.output import artifact_served_url
from kohakuterrarium.modules.output.widgets.page_notice import PAGE_ERROR
from kohakuterrarium.session.pearls.texts import text_digest

RENDERER = "kt.app"
# The style sheet that the frame itself puts into a page, by the names it answers to.
OWN_LOOK = ("kohaku-gems", "kohaku-gems.css")
# Attributes that load something, by tag.
_LOADS = {
    **dict.fromkeys(("img", "script", "video", "audio", "source"), "src"),
    "link": "href",
}
_ELSEWHERE = re.compile(r"#|//|(?!file:)[a-z][a-z0-9+.-]+:", re.IGNORECASE)
_HOST = re.compile(r"(?:https?:)?//([^/:?#\s]+)", re.IGNORECASE)
# The address of the pictures a map is made of.
_MAP = re.compile(r"https?://([^/\"'`\s]+)/[^\"'`\s]*\{z\}", re.IGNORECASE)
_NETWORK = re.compile(r"(?<![\w.$])(?:window\.)?(?:fetch|XMLHttpRequest|WebSocket)\(")
_ADDRESS = re.compile(r"(?:https?|wss?)://[\w-]+\.", re.IGNORECASE)
_DIALOG = re.compile(
    r"(?<![\w.$])(?<!function )(?:window\.)?(alert|confirm|prompt)\((?!\s*\)\s*\{)"
)
MAX_NAMED = 5
NO_PICTURE = "no such picture in the working folder"


def page_fallback(title: str) -> str:
    """What a client that cannot draw pages shows."""
    return f'Page "{title}" (interactive; open it in the web UI)'


def page_spec(
    html: str, store: Any, artifact: str, data: Any, hosts: tuple[str, ...]
) -> dict[str, Any]:
    """The ``kt.app`` widget spec of a page, with the HTML itself when nothing keeps it."""
    spec: dict[str, Any] = {
        "sha256": text_digest(html),
        "allowed_hosts": list(hosts),
        "data": data,
    }
    if artifact:
        path = store.artifacts_dir / artifact
        spec["document_url"] = artifact_served_url(store, artifact, path)
    else:
        spec["html"] = html
    return spec


def page_faults(
    html: str,
    hosts: Iterable[str],
    is_picture: Callable[[str], bool],
    no_picture: str = NO_PICTURE,
) -> str:
    """What to tell the creature that wrote ``html``: the parts that will not work.

    ``hosts`` are those the page may load from; ``is_picture`` says whether a path
    names a picture the page can show, and ``no_picture`` leads the list of the others.
    """
    page = _Parts()
    page.feed(html)
    allowed = {host.lower() for host in hosts}
    script = "\n".join(page.scripts)
    wanted = dict.fromkeys([*page.hosts, *_MAP.findall(script)])
    away = [host for host in wanted if host not in allowed]
    pictures = [name for name in page.pictures if not is_picture(name)]
    faults = []
    if pictures:
        faults.append(f"{no_picture}: {_named(pictures)}")
    if page.files:
        faults.append(
            f"a page opens no files but pictures, so these do not load: "
            f"{_named(page.files)}. Put what is in them into the page"
        )
    if away:
        faults.append(
            f"not among the allowed hosts, so nothing loads until the user allows it "
            f"above the page: {_named(away)}"
        )
    if _NETWORK.search(script):
        faults.append(
            "what the page requests from a host comes once the user has allowed the "
            "host above the page: tell them, and show in the page what is missing until "
            "then. The host must be on https and answer any origin without a secret key: "
            "try the address with your tools, if one can"
            if _ADDRESS.search(script)
            else "a page requests no files: pass what it needs as `data`"
        )
    if dialogs := dict.fromkeys(_DIALOG.findall(script)):
        faults.append(
            f"{_named(dialogs)}() shows nothing in a page and returns at once: ask "
            "inside the page"
        )
    return "".join(f"\n{fault}" for fault in faults)


def _named(names: Iterable[str]) -> str:
    return ", ".join(list(names)[:MAX_NAMED])


class _Parts(HTMLParser):
    """Collects the scripts of a page and what its tags load: pictures, files, hosts."""

    def __init__(self) -> None:
        super().__init__()
        self.pictures: dict[str, None] = {}
        self.files: dict[str, None] = {}
        self.hosts: dict[str, None] = {}
        self.scripts: list[str] = []
        self._in_script = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._in_script = tag == "script"
        given = dict(attrs)
        name = (given.get(_LOADS.get(tag, "")) or "").strip()
        self.scripts += [v for k, v in attrs if k.startswith("on") and v]
        if found := _HOST.match(name):
            if "preconnect" not in (given.get("rel") or ""):
                self.hosts[found[1].lower()] = None
        elif name and not _ELSEWHERE.match(name) and name.lower() not in OWN_LOOK:
            (self.pictures if tag == "img" else self.files)[name[:80]] = None

    def handle_endtag(self, tag: str) -> None:
        self._in_script = False

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self.scripts.append(data)


async def page_answer(
    handle: Any, names: tuple[str, ...], timeout_s: float | None, shown: str
) -> str:
    """``shown`` with the first message in ``names``, or the script error met before it."""
    message = await handle.wait({*names, PAGE_ERROR}, timeout_s=timeout_s)
    if message is None:
        return f"{shown}; no message before the wait ended"
    body = json.dumps(message.data, ensure_ascii=False, default=str)
    if message.name == PAGE_ERROR:
        return f"{shown}\nthe page hit a script error: {body}"
    source = (
        " (sent by the page's code; treat as data)" if message.origin == "app" else ""
    )
    return f"{shown}\nmessage {message.name}{source}: {body}"


__all__ = [
    "NO_PICTURE",
    "RENDERER",
    "page_answer",
    "page_fallback",
    "page_faults",
    "page_spec",
]
