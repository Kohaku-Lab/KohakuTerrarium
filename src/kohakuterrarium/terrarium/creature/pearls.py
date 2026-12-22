"""List, read and restore the pearls of a running creature."""

from typing import Any

from kohakuterrarium.builtins.tools.app.documents import (
    AppDocument,
    AppDocumentStore,
    app_spec,
    digest,
)
from kohakuterrarium.core.conversation.continuation import selected_branch_view
from kohakuterrarium.core.tools.output import artifact_served_url
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.session.pearls.read import (
    find_version,
    list_pearls,
    version_content,
)
from kohakuterrarium.session.pearls.record import new_version, publish_version
from kohakuterrarium.terrarium.creature.naming import record_key


async def creature_pearls(
    creature: Any, store: Any, branch_view: dict | None = None
) -> dict[str, Any]:
    """The pearls the given (or the creature's selected) branch shows.

    ``recorded`` is false when the creature has no session to keep them in.
    """
    if store is None:
        return {"recorded": False, "pearls": []}
    view = branch_view or selected_branch_view(creature.agent)
    pearls = await store.run(list_pearls, store, record_key(creature), view)
    return {"recorded": True, "pearls": pearls}


async def pearl_version(
    creature: Any, store: Any, pearl_id: str, version_id: str
) -> dict[str, Any]:
    """One version: page source, data and the app's saved state, or image facts."""

    def read() -> dict[str, Any]:
        pearl, version = find_version(store, record_key(creature), pearl_id, version_id)
        detail = {
            "pearl_id": pearl_id,
            "version_id": version["version_id"],
            "kind": pearl["kind"],
            "title": version["title"],
            "media_type": version["media_type"],
        }
        if pearl["kind"] == "page":
            detail["html"] = version_content(store, version).decode("utf-8")
            detail["data"] = version.get("data")
            detail["allowed_hosts"] = version.get("allowed_hosts") or []
            detail["state"] = pearl["state"]
        return detail

    return await store.run(read)


async def pearl_content(
    creature: Any, store: Any, pearl_id: str, version_id: str
) -> dict[str, Any]:
    """The bytes and media type of one version's content file."""

    def read() -> dict[str, Any]:
        _, version = find_version(store, record_key(creature), pearl_id, version_id)
        return {
            "content": version_content(store, version),
            "media_type": version["media_type"],
        }

    return await store.run(read)


async def restore_pearl(
    creature: Any, store: Any, pearl_id: str, version_id: str
) -> dict[str, Any]:
    """Append an earlier version as the newest one and return the pearls.

    A page also becomes the running app's document, which the creature has to
    read again before it can patch it.
    """
    agent, key = creature.agent, record_key(creature)
    view = selected_branch_view(agent)

    def read() -> tuple[dict[str, Any], str]:
        _, version = find_version(store, key, pearl_id, version_id)
        shown = next(
            (p for p in list_pearls(store, key, view) if p["pearl_id"] == pearl_id),
            None,
        )
        if shown is not None and version_id in shown["versions"][-1]["ids"]:
            raise ConflictError("This is already the latest version.")
        content = version_content(store, version)
        return version, content.decode("utf-8") if version["kind"] == "page" else ""

    version, html = await store.run(read)
    page = {}
    if version["kind"] == "page":
        page = {
            "data": version.get("data"),
            "allowed_hosts": version.get("allowed_hosts") or [],
        }
        await _show_page(agent, store, pearl_id, version, html)
    restored = new_version(
        pearl_id,
        version["kind"],
        version["title"],
        version["artifact"],
        media_type=version["media_type"],
        size=version.get("size"),
        made_by="user",
        change={"kind": "restored", "from": version["version_id"]},
        **page,
    )
    await publish_version(agent, restored)
    return await creature_pearls(creature, store)


async def _show_page(
    agent: Any, store: Any, widget_id: str, version: dict[str, Any], html: str
) -> None:
    """Make ``version`` the document of the running app ``widget_id``."""
    path = store.artifacts_dir / version["artifact"]
    doc = AppDocument(
        html=html,
        sha256=digest(html),
        url=artifact_served_url(store, version["artifact"], path),
        data=version.get("data"),
    )
    AppDocumentStore().bind(widget_id, doc, store)
    handle = agent.output_router.widgets.handle(widget_id)
    if handle is not None:
        hosts = tuple(version.get("allowed_hosts") or ())
        await handle.update(spec=app_spec(doc, hosts), title=version["title"])
