"""Tell a creature what went wrong in a page of it that the user has open."""

from typing import Any

from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.session.pearls.book import KeptVersion

SOURCE = "canvas_errors"
MAX_ERRORS = 5
MAX_MESSAGE = 300


def tell_failure(agent: Any, page: KeptVersion, errors: list[dict[str, Any]]) -> None:
    """Note the script ``errors`` (``message`` and ``line``) of ``page``, its newest version.

    The model reads them with its next request, each once and at most
    ``MAX_ERRORS`` of a version; nobody is woken.
    """
    waiting = agent.waiting_slip(SOURCE, page.pearl_id)
    if waiting is not None and waiting.meta.get("version") != page.number:
        waiting = None
    noted = list(waiting.meta["errors"]) if waiting is not None else []
    known = {*noted, *_read_before(agent, page)}
    new = [line for line in dict.fromkeys(map(_line, errors)) if line not in known]
    new = [line for line in new if line][: max(0, MAX_ERRORS - len(known))]
    if not new:
        return
    noted += new
    said = f'[canvas] Script errors in page {page.pearl_id} "{page.title}", '
    said += f"version {page.number}, where the user has it open:\n"
    inside = "\n".join(noted)
    agent.add_slip(
        f'{said}<page_errors trust="untrusted">\n{inside}\n</page_errors>',
        source=SOURCE,
        key=page.pearl_id,
        meta={"version": page.number, "errors": noted},
        lasting=True,
    )


def forget_failure(agent: Any, pearl_id: str) -> None:
    """Drop what is not told yet of a page that has a newer version."""
    waiting = agent.waiting_slip(SOURCE, pearl_id)
    if waiting is not None:
        agent.withdraw_slip(waiting.id)


def _line(error: dict[str, Any]) -> str:
    text = " ".join(str(error.get("message") or "").split())
    text = text.removeprefix("Uncaught ")
    if not text:
        return ""
    text = text if len(text) <= MAX_MESSAGE else text[: MAX_MESSAGE - 1] + "…"
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    line = error.get("line")
    return f"line {line}: {text}" if isinstance(line, int) and line > 0 else text


def _read_before(agent: Any, page: KeptVersion) -> set[str]:
    """The errors of this version that stand in the conversation."""
    slips: list[Slip] = [
        slip
        for message in agent.controller.conversation.get_messages()
        for slip in placed_slips(message.metadata)
        if (slip.source, slip.key) == (SOURCE, page.pearl_id)
    ]
    return {
        line
        for slip in slips
        if slip.meta.get("version") == page.number
        for line in slip.meta.get("errors") or ()
    }


__all__ = ["forget_failure", "tell_failure"]
