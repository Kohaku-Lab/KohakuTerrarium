"""List, read, make, change, restore and delete the pearls of a running creature."""

import asyncio
import hashlib
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.canvas.page import (
    RENDERER,
    page_fallback,
    page_spec,
)
from kohakuterrarium.builtins.tools.canvas.picture import load_picture
from kohakuterrarium.core.conversation.continuation import selected_branch_view
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.pearls.begun import (
    begin_change,
    end_change,
    untold_changes,
    write_out,
)
from kohakuterrarium.session.pearls.book import KeptVersion, PearlBook, pearl_book
from kohakuterrarium.session.pearls.deletion import (
    delete_files,
    deletion_in,
    hidden_record,
    leave_untold,
    record_hidden,
    untold_deletions,
)
from kohakuterrarium.session.pearls.failed import tell_failure
from kohakuterrarium.session.pearls.own import (
    OwnVersion,
    changed_version,
    restored_version,
)
from kohakuterrarium.session.pearls.read import (
    hidden_pearls,
    pearl_lists,
    pearl_with_content,
    read_content,
    read_version,
    session_agents,
)
from kohakuterrarium.session.pearls.record import (
    image_pearl_id,
    new_pearl_id,
    new_version,
    publish_version,
)
from kohakuterrarium.session.pearls.texts import TEXT_TYPES, keep_text
from kohakuterrarium.session.pearls.told import tell_change, tell_deletion
from kohakuterrarium.session.store.records.artifacts import resolve_artifact_file
from kohakuterrarium.terrarium.creature.naming import record_key


async def creature_pearls(
    creature: Any, store: Any, branch_view: dict | None = None
) -> dict[str, Any]:
    """The pearls the given (or the creature's selected) branch shows.

    ``recorded`` is false when the creature has no session to keep them in, and
    ``deleted`` holds the artifacts of each one the user deleted, by its id.
    """
    if store is None:
        return {"recorded": False, "pearls": [], "deleted": {}}
    view = branch_view or selected_branch_view(creature.agent)
    return await store.run(pearl_lists, store, record_key(creature), view)


async def pearl_version(
    creature: Any, store: Any, pearl_id: str, version_id: str
) -> dict[str, Any]:
    """One version: its text, a page's data and saved state, or image facts."""
    key = record_key(creature)
    return await store.run(read_version, store, key, pearl_id, version_id)


async def pearl_content(
    creature: Any, store: Any, pearl_id: str, version_id: str
) -> dict[str, Any]:
    """The bytes and media type of one version's content file."""
    key = record_key(creature)
    return await store.run(read_content, store, key, pearl_id, version_id)


async def restore_pearl(
    creature: Any, store: Any, pearl_id: str, version_id: str
) -> dict[str, Any]:
    """Append an earlier version as the newest one and return the pearls.

    A page also becomes the document of the running widget.
    """
    book, key = _own_book(creature), record_key(creature)
    async with _changing(book, store):
        newest = await book.version(pearl_id)
        made = await store.run(
            restored_version, store, key, newest, pearl_id, version_id
        )
        await _add_own(creature.agent, store, book, newest, made)
    return await creature_pearls(creature, store)


async def save_pearl(
    creature: Any,
    store: Any,
    pearl_id: str,
    based_on: str,
    content: str | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Append the user's own text or title as the newest version; returns the pearls.

    The creature reads of it with its next message.

    ``based_on`` is the version the user started from. When a newer one exists
    nothing is saved and :class:`ConflictError` is raised.
    """
    book = _own_book(creature)
    async with _changing(book, store):
        newest = await book.version(pearl_id)
        made = await store.run(
            changed_version, store, book.creature, newest, based_on, content, title
        )
        if made is not None:
            await _add_own(creature.agent, store, book, newest, made)
    return await creature_pearls(creature, store)


async def _add_own(
    agent: Any,
    store: Any,
    book: PearlBook,
    newest: KeptVersion | None,
    made: OwnVersion,
) -> None:
    """Record the user's version, show it where the pearl is open, tell the creature."""
    record, name = made.record, book.creature
    pearl_id = record["pearl_id"]
    await store.run(begin_change, store, name, newest, record)
    kept = await book.add(record, made.content)
    await store.run(write_out, store)
    if record["kind"] == "page":
        await _show_page(agent, store, pearl_id, record, made.content)
    if newest is not None:
        await tell_change(agent, book, newest, kept)
        await store.run(end_change, store, name, pearl_id)


@asynccontextmanager
async def _changing(book: PearlBook, store: Any) -> AsyncIterator[None]:
    """Hold ``book`` for a change by the user, over once the session's file has it.

    So it is for a change that was made before: whoever asks again is told of the
    newer version only when that is in the file.
    """
    async with book.lock:
        try:
            yield
        finally:
            await store.run(write_out, store)


async def delete_pearl(
    creature: Any, store: Any, pearl_id: str, version_id: str = ""
) -> dict[str, Any]:
    """Delete a pearl for the user, with every version; returns the pearls left.

    The creature reads of it with its next message. ``version_id`` names the record.
    """
    book, agent = _own_book(creature), creature.agent
    async with book.lock:
        found = await store.run(
            deletion_in, store, record_key(creature), pearl_id, version_id
        )
        if not found.recorded:
            await _record_deletion(agent, found.record)
        await store.run(write_out, store)
        await store.run(delete_files, store, found.files)
    return await creature_pearls(creature, store)


async def catch_up_pearls(creatures: Iterable[Any], store: Any) -> None:
    """Delete what was hidden in a copy of a session that goes on from here.

    ``creatures`` are the running ones of it; each reads of it with its next message,
    and of what the user deleted or changed before without a word to it.
    """
    agents = {record_key(creature): creature.agent for creature in creatures}
    for row in await store.run(hidden_pearls, store):
        if (agent := agents.get(row["creature"])) is not None:
            async with pearl_book(agent).lock:
                await _record_deletion(agent, hidden_record(row))
    await store.run(record_hidden, store)
    for name, agent in agents.items():
        for record in await store.run(untold_deletions, store, name):
            tell_deletion(agent, record)
        for before, now in await store.run(untold_changes, store, name):
            await tell_change(agent, pearl_book(agent), before, now)
            await store.run(end_change, store, name, now.pearl_id)
    everyone = await store.run(session_agents, store, next(iter(agents), ""))
    await store.run(leave_untold, store, [n for n in everyone if n and n not in agents])


async def _record_deletion(agent: Any, record: dict[str, Any]) -> None:
    await publish_version(agent, record)
    pearl_id = record["pearl_id"]
    pearl_book(agent).forget(pearl_id)
    page = agent.output_router.widgets.handle(pearl_id)
    if page is not None:
        await page.close()
    tell_deletion(agent, record)


async def report_page_errors(
    creature: Any,
    store: Any,
    pearl_id: str,
    version_id: str,
    errors: list[dict[str, Any]],
) -> dict[str, Any]:
    """Tell the creature what failed in a page the user has open, if it is still the newest.

    It reads of it with its next request. ``version_id`` may be ``latest``; ``told``
    is false for an earlier version.
    """
    book = _own_book(creature)
    async with book.lock:
        newest = await book.version(pearl_id)
        if newest is None or newest.creature != book.creature:
            raise NotFoundError("This pearl is not in the session.")
        current = newest.kind == "page" and version_id in ("latest", *newest.ids)
        if current:
            tell_failure(creature.agent, newest, errors)
        return {"told": current}


async def make_pearl(
    creature: Any,
    store: Any,
    kind: str,
    title: str,
    content: str | None = None,
    artifact: str | None = None,
) -> dict[str, Any]:
    """Keep text, or a picture of the session, as a new pearl of the user's making.

    Returns the pearls with ``pearl_id``, the new one. What a pearl of the same
    kind already holds makes no second one.
    """
    agent = creature.agent
    book, title = _own_book(creature), title.strip()
    if kind == "image":
        file = resolve_artifact_file(Path(store.artifacts_dir), artifact or "")
        try:
            picture = await asyncio.to_thread(load_picture, file)
        except (OSError, ValueError) as exc:
            raise InvalidRequestError(str(exc)) from exc
        raw, media_type = picture.data, picture.media_type
        title = title or file.name
    elif kind in TEXT_TYPES:
        if not title or not (content or "").strip():
            raise InvalidRequestError("A new pearl needs a title and content.")
        raw, media_type = content.encode("utf-8"), TEXT_TYPES[kind]
    else:
        raise InvalidRequestError(f"Unknown kind of pearl: {kind}")
    digest, view = hashlib.sha256(raw).hexdigest(), selected_branch_view(agent)
    async with _changing(book, store):
        known = await store.run(
            pearl_with_content, store, book.creature, digest, view, kind
        )
        if known:
            return {**await creature_pearls(creature, store), "pearl_id": known}
        if kind == "image":
            pearl_id = image_pearl_id(artifact)
        else:
            artifact = keep_text(store, kind, content)
            if not artifact:
                raise OSError("The new pearl could not be written to the session.")
            pearl_id = new_pearl_id()
            if kind == "page":
                pearl_id = await _open_page(agent, store, title, content, artifact)
        version = {
            "kind": kind,
            "title": title,
            "media_type": media_type,
            "size": len(raw),
        }
        await book.add(_by_user(pearl_id, version, artifact, {"kind": "made"}, {}), raw)
    return {**await creature_pearls(creature, store), "pearl_id": pearl_id}


def _own_book(creature: Any) -> PearlBook:
    """The creature's pearls, when it has a session that can take new versions."""
    book = pearl_book(creature.agent)
    if book.store is None:
        raise NotFoundError("This creature has no session.")
    return book


def _by_user(
    pearl_id: str,
    version: dict[str, Any],
    artifact: str,
    change: dict[str, Any],
    page: dict[str, Any],
) -> dict[str, Any]:
    return new_version(
        pearl_id,
        version["kind"],
        version["title"],
        artifact,
        media_type=version["media_type"],
        size=version.get("size"),
        made_by="user",
        change=change,
        **page,
    )


async def _open_page(
    agent: Any, store: Any, title: str, html: str, artifact: str
) -> str:
    """Show ``html`` as a page of its own on the canvas; returns its id."""
    handle = await agent.output_router.widgets.open(
        RENDERER,
        page_spec(html, store, artifact, None, ()),
        title=title,
        surface="canvas",
        fallback=page_fallback(title),
        unseen=True,
    )
    return handle.id


async def _show_page(
    agent: Any, store: Any, widget_id: str, version: dict[str, Any], content: bytes
) -> None:
    """Make ``version`` the document of the running page ``widget_id``."""
    handle = agent.output_router.widgets.handle(widget_id)
    if handle is None:
        return
    title, hosts = version["title"], tuple(version.get("allowed_hosts") or ())
    html = content.decode("utf-8")
    spec = page_spec(html, store, version["artifact"], version.get("data"), hosts)
    await handle.update(spec=spec, title=title, fallback=page_fallback(title))
