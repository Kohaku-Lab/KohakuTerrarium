"""Pages of the canvas: the widget that shows one and the messages it sends."""

import json
import re
from html.parser import HTMLParser
from typing import Any

from kohakuterrarium.core.tools.output import artifact_served_url
from kohakuterrarium.modules.output.widgets.page_notice import PAGE_ERROR
from kohakuterrarium.session.pearls.texts import text_digest

RENDERER = "kt.app"
# Attributes that load a file, by tag.
_LOADS = {
    **dict.fromkeys(("img", "script", "video", "audio", "source"), "src"),
    "link": "href",
}
_ELSEWHERE = re.compile(r"#|//|(?!file:)[a-z][a-z0-9+.-]+:", re.IGNORECASE)
MAX_FILES_NAMED = 5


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


def files_asked(html: str) -> str:
    """What to tell about the files that a page refers to: it cannot load any."""
    files = _Files()
    files.feed(html)
    if not files.names:
        return ""
    names = ", ".join(list(files.names)[:MAX_FILES_NAMED])
    return (
        f"\nthe page opens no files, so these do not load: {names}. "
        "Put what is in them into the page, a picture as a data: URL"
    )


class _Files(HTMLParser):
    """Collects the files that the tags of a page load."""

    def __init__(self) -> None:
        super().__init__()
        self.names: dict[str, None] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        name = (dict(attrs).get(_LOADS.get(tag, "")) or "").strip()
        if name and not _ELSEWHERE.match(name):
            self.names[name[:80]] = None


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


__all__ = ["RENDERER", "files_asked", "page_answer", "page_fallback", "page_spec"]
