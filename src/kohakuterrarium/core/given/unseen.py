"""What a model that takes no pictures gets in the place of each."""

import os
from pathlib import Path
from typing import Any

from kohakuterrarium.core.given.files import own_copy
from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.message import ImagePart, TextPart, content_part_from_dict
from kohakuterrarium.llm.senses import Senses, senses_of

_PAGE = "pdf_page"


def llm_sees(llm: Any) -> bool:
    """Whether a model takes pictures."""
    return senses_of(llm).pictures


def agent_senses(agent: Any) -> Senses:
    """What a creature gets of what it is given; other harnesses play nothing."""
    llm = getattr(agent, "llm", None)
    supports = getattr(agent, "supports", None)
    if not callable(supports):
        return senses_of(llm)
    return Senses(pictures=supports("images") and llm_sees(llm))


def agent_sees(agent: Any) -> bool:
    """Whether a creature gets the pictures it is given."""
    return agent_senses(agent).pictures


def picture_place(part: ImagePart, store: Any) -> str:
    """The file of a picture that a creature may open; empty without one (blocking).

    The place it was told before stays, also in a copy of the session.
    """
    if part.place and os.path.isfile(part.place):
        return part.place
    session = getattr(store, "path", None)
    if session is None:
        return ""
    try:
        return str(own_copy(part.url, Path(session)) or "")
    except (KTError, OSError, ValueError):
        return ""


def picture_text(part: ImagePart, place: str) -> str:
    """What names a given picture and tells where it is."""
    return f"Attached picture: {part.source_name or Path(place).name}\nPath: {place}"


def _said(parts: list[ImagePart], told: str, store: Any) -> str:
    named = []
    for part in parts:
        place = "" if part.source_type == _PAGE else picture_place(part, store)
        place = "" if place in told else place
        name = part.source_name or "a picture"
        named.append(f"{name} ({place})" if place else name)
    return f"[You do not see pictures. Left out here: {', '.join(named)}]"


def _without(message: dict[str, Any], store: Any) -> dict[str, Any]:
    content = message.get("content")
    if not isinstance(content, list):
        return message
    typed = [content_part_from_dict(one) for one in content if isinstance(one, dict)]
    pictures = [one for one in typed if isinstance(one, ImagePart)]
    if not pictures:
        return message
    left = [one for one in content if one.get("type") != "image_url"]
    told = "\n".join(one.text for one in typed if isinstance(one, TextPart))
    note = {"type": "text", "text": _said(pictures, told, store)}
    return {**message, "content": [*left, note]}


def without_pictures(messages: list[dict[str, Any]], store: Any) -> list[dict]:
    """``messages`` with the names and places of pictures instead of the pictures."""
    return [_without(message, store) for message in messages]


__all__ = [
    "agent_sees",
    "agent_senses",
    "llm_sees",
    "picture_place",
    "picture_text",
    "without_pictures",
]
