"""User actions on a session summary: write it by hand, or regenerate it now.

Both work on a live store (through its hook's model) and on a saved store
(through the summary-model setting, else the heuristic).
"""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.plugin.usage import last_rows
from kohakuterrarium.studio.identity.session_summary import settings_now
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)
from kohakuterrarium.studio.persistence.session_index.hooks import push_index_update
from kohakuterrarium.studio.persistence.session_index.exchange import primary_agent
from kohakuterrarium.studio.sessions.summary.record import (
    USER,
    clear_summary,
    read_summary,
    write_summary,
)
from kohakuterrarium.studio.sessions.summary.sources import one_line
from kohakuterrarium.studio.sessions.summary.tracking import (
    ROLE,
    hook_of,
    summary_llm,
)
from kohakuterrarium.studio.sessions.summary.writer import (
    MANUAL,
    count_turns,
    summarize,
)
from kohakuterrarium.terrarium.session.joined_name import write_name


async def reindex(store: Any) -> None:
    """Push ``store``'s row into its session directory's listing index now."""
    index = await asyncio.to_thread(get_session_index_default, Path(store.path).parent)
    await store.run(push_index_update, store, index)


def _apply_title(store: Any, title: str) -> dict:
    write_name(store.meta, title, chosen=bool(title))
    return {"title": title}


async def set_title(store: Any, title: str) -> dict:
    """Store the session's display name in ``meta["name"]``; empty clears it."""
    return await store.run(_apply_title, store, " ".join((title or "").split()))


def _apply_user_text(store: Any, text: str) -> dict:
    if not text:
        clear_summary(store)
        return {}
    return write_summary(store, text, USER, count_turns(store))


async def set_user_summary(store: Any, text: str) -> dict:
    """Store ``text`` as a ``user`` summary; empty text hands it back to automatic."""
    return await store.run(_apply_user_text, store, one_line(text or ""))


async def regenerate(store: Any) -> dict:
    """Write a fresh summary from the configured source, replacing any summary.

    ``failed`` of the answer, which is not stored, says why the model did not write it.
    """
    settings = await settings_now()
    hook = hook_of(store)
    agent = primary_agent(await store.run(store.load_meta))
    used: list[dict] = []
    if hook is not None:

        def factory() -> Any:
            return hook.llm_for(agent, settings)

        def count(llm: Any) -> None:
            hook.count(agent, llm)

    else:

        def factory() -> Any:
            return summary_llm(None, settings)

        def count(llm: Any) -> None:
            used.extend(last_rows(ROLE, llm))

    why: list[str] = []
    record = await summarize(
        store,
        settings,
        llm_factory=factory,
        reason=MANUAL,
        failed=why.append,
        count=count,
    )
    for row in used:
        row["name"] = row.pop("subagent")
        await store.run(store.append_event, agent, "subagent_token_usage", row)
    if record is None:
        record = read_summary(await store.run(store.load_meta))
    return {**record, "failed": why[0]} if why else record
