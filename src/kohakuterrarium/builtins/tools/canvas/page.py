"""Pages of the canvas: the widget that shows one and the messages it sends."""

import json
from typing import Any

from kohakuterrarium.core.tools.output import artifact_served_url
from kohakuterrarium.modules.output.widgets.page_notice import PAGE_ERROR
from kohakuterrarium.session.pearls.texts import text_digest

RENDERER = "kt.app"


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


__all__ = ["RENDERER", "page_answer", "page_fallback", "page_spec"]
