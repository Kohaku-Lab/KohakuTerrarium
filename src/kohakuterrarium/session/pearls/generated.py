"""Pictures and videos that a model generates, kept as pearls."""

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote

from kohakuterrarium.session.conversation.continuation import selected_branch_view
from kohakuterrarium.session.pearls.read import list_pearls
from kohakuterrarium.session.pearls.record import (
    IMAGE_TYPES,
    Kind,
    image_pearl_id,
    new_version,
    publish_version,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Metadata of a tool result with pictures: a :class:`Made`.
MADE_OF = "_made_of"
MAX_TITLE = 60
_DIGEST = re.compile(r"/([0-9a-f]{64})(?:[/.]|$)")


@dataclass(frozen=True)
class Made:
    """What a tool says about the pictures or the video in its result.

    ``sources`` are the content hashes of the pictures it was made from, ``pearl``
    is the one it changes, ``artifact`` the file when the tool has stored it itself.
    """

    prompt: str
    title: str = ""
    sources: tuple[str, ...] = ()
    pearl: str = ""
    kind: Kind = "image"
    artifact: str = ""


@dataclass(frozen=True)
class Place:
    """Where a generated file goes: its title, and the pearl it is the next version of."""

    title: str
    pearl_id: str = ""
    number: int = 1
    # The file of the version before it.
    before: str = ""


def content_digest(url: str) -> str:
    """The content hash inside the URL of a stored picture, or an empty string."""
    found = _DIGEST.search(url or "")
    return found.group(1) if found else ""


def short_title(text: str) -> str:
    """The beginning of ``text`` as a title, up to the end of a word."""
    line = " ".join(text.split())
    if len(line) <= MAX_TITLE:
        return line
    cut = line[: MAX_TITLE + 1].rpartition(" ")[0]
    return (cut if len(cut) > MAX_TITLE // 2 else line[:MAX_TITLE]).rstrip(" ,.;:(-")


async def place_of(agent: Any, made: Made) -> Place:
    """The pearl a result belongs to.

    It is the one it changes; without a title of its own also the only pearl among
    its sources. Everything else becomes a new one.
    """
    title = short_title(made.title)
    store = _store_of(agent)
    if store is not None and (made.pearl or (made.sources and not title)):
        view = selected_branch_view(agent)
        try:
            pearls = await store.run(list_pearls, store, agent.config.name, view)
        except Exception as e:  # noqa: BLE001 - the picture is delivered without it
            logger.warning("Pearls not read", error=str(e))
            pearls = []
        named = [p for p in pearls if p["pearl_id"] == made.pearl]
        held = named or [p for p in pearls if not title and _holds(p, made)]
        if len(held) == 1:
            [pearl] = held
            number = len(pearl["versions"]) + 1
            before = pearl["versions"][-1]["artifact"] or ""
            return Place(title or pearl["title"], pearl["pearl_id"], number, before)
    return Place(title or short_title(made.prompt))


def _holds(pearl: dict[str, Any], made: Made) -> bool:
    """Whether a version of ``pearl`` is one of the sources."""
    digests = {content_digest(f"/{v['artifact']}") for v in pearl["versions"]} - {""}
    return pearl["kind"] == made.kind and not digests.isdisjoint(made.sources)


async def keep_generated(
    agent: Any,
    artifacts: list[str],
    place: Place,
    kind: Kind = "image",
    *,
    job_id: str = "",
) -> str:
    """Make each stored file in ``artifacts`` a pearl, or the next version at ``place``.

    Returns what the creature is told about them. Of several files each is a pearl
    of its own. ``job_id`` is the tool call that made them.
    """
    store = _store_of(agent)
    if store is None:
        return ""
    if len(artifacts) > 1:
        place = Place(place.title)
    kept = []
    for path in artifacts:
        try:
            kept.append(await _keep(agent, store, path, place, kind, job_id))
        except Exception as e:  # noqa: BLE001 - the picture itself is already delivered
            logger.warning("Generated picture not kept as a pearl", error=str(e))
    return "\n".join(kept)


async def _keep(
    agent: Any, store: Any, artifact: str, place: Place, kind: Kind, job_id: str
) -> str:
    name = PurePosixPath(artifact)
    file = Path(store.artifacts_dir) / artifact
    pearl_id = place.pearl_id or image_pearl_id(artifact)
    title = place.title or name.name
    media_type = IMAGE_TYPES.get(name.suffix.lstrip(".").lower(), "image/png")
    # The page already shows the picture in the message.
    version = new_version(
        pearl_id,
        kind,
        title,
        artifact,
        media_type="video/mp4" if kind == "video" else media_type,
        size=file.stat().st_size,
        change={"kind": "edited"} if place.pearl_id else None,
        surface="chat",
        job_id=job_id,
    )
    await publish_version(agent, version)
    if artifact == place.before:
        said = f'{kind} {pearl_id} "{title}" came out the same as version {place.number - 1}'
    else:
        said = f'{kind} {pearl_id} "{title}" version {place.number}, shown to the user'
    return f"{said}\nFile, for other tools: {file.as_posix()}"


async def keep_answered_picture(agent: Any, picture: Any) -> None:
    """Keep a picture that a model put into its answer, once it is a stored file."""
    if path := stored_path(picture.url):
        made = Made(picture.revised_prompt or "")
        await keep_generated(agent, [path], await place_of(agent, made))


def stored_path(url: str) -> str:
    """The artifact path inside a served URL, or an empty string."""
    return unquote(url.partition("/artifacts/")[2])


def _store_of(agent: Any) -> Any:
    """The session that keeps the versions, or ``None``."""
    store = getattr(agent, "session_store", None)
    return store if hasattr(store, "event_digest") else None


__all__ = [
    "MADE_OF",
    "Made",
    "Place",
    "content_digest",
    "keep_answered_picture",
    "keep_generated",
    "place_of",
    "short_title",
    "stored_path",
]
