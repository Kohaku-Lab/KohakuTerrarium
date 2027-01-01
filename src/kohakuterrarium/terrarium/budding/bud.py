"""Make a second creature out of a living one, which goes on meanwhile."""

import asyncio
import re
import time
from collections.abc import Iterable
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, Any
from uuid import uuid4

import kohakuterrarium.terrarium.channels.channels as _channels
import kohakuterrarium.terrarium.graph.checkpoint as _checkpoint
import kohakuterrarium.terrarium.graph.topology as _topology
import kohakuterrarium.terrarium.session.autosession as _autosession
from kohakuterrarium.bootstrap.llm import config_names_llm
from kohakuterrarium.core.config.saved import saved_agent_config
from kohakuterrarium.core.conversation.file_note import BEGAN_AS_BUD, FILE_NOTE
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.llm.profiles.access import supports_becoming_two
from kohakuterrarium.session.creature_ids import _safe_creature_id, next_free
from kohakuterrarium.session.resume.async_flow import inject_saved_state_async
from kohakuterrarium.session.store.inherited.begin import (
    Taken,
    begin_bud,
    taken_after,
)
from kohakuterrarium.terrarium.budding.asked import OWN, SAME, BudAsked
from kohakuterrarium.terrarium.budding.copies import sweep_soon
from kohakuterrarium.terrarium.budding.descent import Descent, keep_descent
from kohakuterrarium.terrarium.budding.folder import (
    OwnFolder,
    make_own,
    tidy,
    why_not,
)
from kohakuterrarium.terrarium.budding.leaving import buds_place, session_folders
from kohakuterrarium.terrarium.budding.words import SOURCE, became_two, beginning
from kohakuterrarium.terrarium.child_model import caller_model
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.creature.kept_inputs import send_kept
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.graph.identity import (
    creature_name_aliases,
    ensure_graph_name_available,
)
from kohakuterrarium.terrarium.graph.manifest import capture_config
from kohakuterrarium.terrarium.tools.inherit import (
    child_workspace_refusal,
    inherited_settings,
)
from kohakuterrarium.utils.limits import limits_of, under
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)


# Why a creature cannot become two.
_CANNOT = {
    "outside": "{name} is an agent outside KohakuTerrarium: its conversation is not here, "
    "so it cannot become two.",
    "program": "{name} is run by another program, which keeps the conversation itself. "
    "KohakuTerrarium cannot copy it, so it cannot become two.",
    "unsaved": "{name} has no session that is saved, so it cannot become two.",
}


def refusal(creature: Creature) -> str:
    """Why ``creature`` cannot become two; empty when it can.

    One of ``outside``, ``program`` (another one runs it) and ``unsaved``.
    """
    if is_guest(creature):
        return "outside"
    if not supports_becoming_two(creature.agent):
        return "program"
    if getattr(creature.agent, "session_store", None) is None:
        return "unsaved"
    return ""


def why_same_folder(engine: "Terrarium", creature: Creature) -> str:
    """Why a bud of ``creature`` has to work in the same folder, or empty (blocking).

    One of ``limited``, ``elsewhere``, ``sandbox`` and those of :func:`why_not`.
    """
    if limits_of(creature) is not None:
        return "limited"
    if hands_of(creature.agent) is not None:
        return "elsewhere"
    if child_workspace_refusal(creature.agent, str(buds_place(engine))):
        return "sandbox"
    return why_not(folder_of(creature))


def folder_of(creature: Creature) -> str:
    """The folder ``creature`` works in."""
    return str(creature.agent.executor._working_dir)


async def bud(
    engine: "Terrarium",
    original: Creature,
    asked: BudAsked = BudAsked(),
    *,
    parent: Creature | None = None,
    **adding: Any,
) -> Creature:
    """Make a bud of ``original`` and start it; ``original`` is not interrupted.

    The user makes it without ``parent``: it is privileged when the original is, else it
    has the same creator. With ``parent`` it is a child of that creature, which gives it
    its task. ``adding`` are further arguments of ``Terrarium.add_creature``. A failure
    leaves nothing behind.
    """
    if why := refusal(original):
        raise InvalidRequestError(_CANNOT[why].format(name=original.name))
    if asked.folder not in ("", OWN, SAME):
        raise InvalidRequestError(f"folder is {OWN!r} or {SAME!r}")
    with under(limits_of(original)):
        return await engine.arrivals.run(_bud(engine, original, asked, parent, adding))


async def _bud(
    engine: "Terrarium",
    original: Creature,
    asked: BudAsked,
    parent: Creature | None,
    adding: dict[str, Any],
) -> Creature:
    graph_id = original.graph_id
    name = name_for(engine, original, asked.name.strip(), asked.taken)
    taken, store = await _taken(original, asked)
    own = await _own_folder(engine, original, asked.folder, name, str(store.path))
    try:
        # It is in the record of the graph only with its own record.
        with _checkpoint.suppress(engine, original):
            made = await _add(engine, original, name, own, parent, adding)
            try:
                await _bring_up(
                    engine, original, made, taken, store, own, parent, asked.word
                )
            except BaseException:
                await _take_back(engine, made)
                raise
    except BaseException:
        if own is not None:
            await asyncio.shield(asyncio.to_thread(tidy, own))
        raise
    if parent is None:
        await engine.enroll_members(graph_id)
    _checkpoint.note_attendance(engine, time.time())
    await _checkpoint.checkpoint(engine, made.graph_id)
    if parent is not original:
        task = asked.task if parent is None else ""
        original.agent.add_slip(
            became_two(made.name, original.name, own, task),
            source=SOURCE,
            key=f"became:{record_key(made)}",
            in_summary=True,
            lasting=True,
            any_branch=True,
        )
    if parent is None:
        _say(engine, made, asked.task)
        _say(engine, original, asked.word)
    logger.info("A creature became two", original=original.name, bud=made.name)
    return made


async def _take_back(engine: "Terrarium", made: Creature) -> None:
    if made.creature_id in engine:
        await asyncio.shield(engine.remove_creature(made, split=False))


def name_for(
    engine: "Terrarium", original: Creature, wanted: str = "", also: Iterable[str] = ()
) -> str:
    """The name of a bud: ``wanted``, or the next free one after its original.

    ``also`` are names that are taken on other machines. Raises when ``wanted`` is.
    """
    graph_id = original.graph_id
    if wanted:
        ensure_graph_name_available(
            engine._topology, engine._creatures, graph_id=graph_id, name=wanted
        )
        if wanted in also:
            raise InvalidRequestError(f"The team has a {wanted} already.")
        return wanted
    members = engine.get_graph(graph_id).creature_ids
    taken = {
        alias
        for one in members
        for alias in creature_name_aliases(engine.get_creature(one))
    }
    taken.update(also)
    base, descent = original.name, original.descent
    if descent is not None and re.fullmatch(re.escape(descent.name) + r"_\d+", base):
        base = descent.name
    return next_free(base, taken)


async def _taken(original: Creature, asked: BudAsked) -> tuple[Taken, Any]:
    """What of the conversation the bud begins with, and the session it is in."""
    agent = original.agent
    if asked.turn is not None:
        store = agent.session_store
        await store.run(store.flush)
        args = (record_key(original), asked.turn, asked.branch)
        return await store.run(taken_after, store, *args), store
    boundary = await agent._session_output.last_boundary()
    store = agent.session_store
    before = await store.run(boundary.place)
    return (
        Taken(
            before,
            boundary.branch,
            boundary.conversation.snapshot_messages(),
            boundary.compact,
            boundary.is_open,
        ),
        store,
    )


async def _own_folder(
    engine: "Terrarium", original: Creature, wanted: str, name: str, session: str
) -> OwnFolder | None:
    if wanted == SAME:
        return None
    why = await asyncio.to_thread(why_same_folder, engine, original)
    if why and wanted == OWN:
        raise InvalidRequestError(
            f"{name} cannot get a copy of its own of {folder_of(original)}: "
            f"{_WHY[why]}"
        )
    if why:
        return None
    place = buds_place(engine)
    sweep_soon(place, session_folders(engine))
    return await asyncio.to_thread(make_own, folder_of(original), place, name, session)


_WHY = {
    "limited": "this account starts no programs, and Git is one.",
    "elsewhere": "it works on another computer.",
    "sandbox": "its sandbox keeps it in that folder.",
    "not_a_repository": "it is not a Git project.",
    "no_git": "Git is not installed.",
    "no_commit": "the Git project has no commit yet.",
}


async def _add(
    engine: "Terrarium",
    original: Creature,
    name: str,
    own: OwnFolder | None,
    parent: Creature | None,
    adding: dict[str, Any],
) -> Creature:
    """The new creature with everything its original was built with, not started."""
    agent = original.agent
    model = caller_model(agent)
    pwd = own.folder if own is not None else folder_of(original)

    # What a creature passes on to a child holds for a bud of its team as well.
    def passed_on(built: Creature) -> dict[str, Any]:
        return inherited_settings(parent.agent, built.agent, pwd)

    settings = passed_on if parent is not None else original.unsettled
    config = saved_agent_config(capture_config(original))
    config.output_wiring = []
    made = await engine.add_creature(
        config,
        graph=original.graph_id,
        creature_id=_safe_creature_id(name),
        name=name,
        # One that names no model goes on with that of its original.
        llm=model.live or (None if config_names_llm(config) else model.selector),
        pwd=pwd,
        io="hosted",
        tools=list(original.given_tools) or None,
        is_privileged=original.is_privileged if parent is None else False,
        parent_creature_id=(
            original.parent_creature_id if parent is None else parent.creature_id
        ),
        session=False,
        start=False,
        settings=settings,
        _generation=original.generation if parent is None else None,
        **adding,
    )
    if model.live is not None:
        if made.agent.llm is agent.llm:
            made.agent.share_llm()
    else:
        made.agent._llm_spec = None
    if parent is None:
        made.spawn = replace(original.spawn)
    made.config_name = original.config_name
    made.config_ref, made.source_ref = original.config_ref, original.source_ref
    if original.output_log is not None:
        made.keep_output_log(original.output_log.max_entries)
    return made


async def _bring_up(
    engine: "Terrarium",
    original: Creature,
    made: Creature,
    taken: Taken,
    store: Any,
    own: OwnFolder | None,
    parent: Creature | None,
    word: str,
) -> None:
    """Give the bud its history, its ears and its folder, and start it."""
    if original.agent.session_store is not store:
        raise InvalidRequestError("The team changed meanwhile. Try again.")
    key, bud_key = record_key(original), record_key(made)
    session = str(store.meta.get("session_id") or "")
    descent = Descent(key, original.name, time.time(), session, own)
    about = {"name": made.name, "of_name": original.name}
    note = {"kind": BEGAN_AS_BUD, "of": original.name}
    if own is not None:
        note |= {"folder": own.folder, "branch": own.branch}
    manager = getattr(original.agent, "plugins", None)
    without = manager.not_for_buds() if manager is not None else set()

    def begin() -> None:
        begin_bud(store, key, bud_key, taken, about, without)
        store.append_event(bud_key, FILE_NOTE, note)
        keep_descent(store, bud_key, descent)

    await store.run(begin)
    is_given = original.agent._llm_is_given
    await inject_saved_state_async(made.agent, store, bud_key, keep_model=is_given)
    # Who shows it reads its history from the session.
    made.agent._pending_resume_events = None
    made.agent.go_on_from(original.agent)
    _listen(engine, original, made)
    _autosession.register_agents_in_meta(store, [bud_key])
    made.agent.attach_session_store(store)
    made.descent = descent
    creator = parent.name if parent is not None else ""
    made.agent.add_slip(
        beginning(made.name, original.name, own, creator, word),
        source=SOURCE,
        key="begun",
        in_summary=True,
        lasting=True,
        any_branch=True,
    )
    await engine.settle(made)
    await engine.start(made)
    if parent is not None:
        engine._emit_parent_link(made, "added")


def _listen(engine: "Terrarium", original: Creature, made: Creature) -> None:
    """Put the bud on the channels of its original; outputs stay the original's."""
    graph = engine.get_graph(original.graph_id)
    channels = engine._environments[original.graph_id].shared_channels
    own = {name for name, one in graph.channels.items() if one.direct}
    cid, state = made.creature_id, engine._topology
    for name in sorted(graph.send_edges.get(original.creature_id, set()) - own):
        _topology.set_send(state, cid, name, sending=True)
        made.send_channels = sorted({*made.send_channels, name})
    for name in sorted(graph.listen_edges.get(original.creature_id, set()) - own):
        _topology.set_listen(state, cid, name, listening=True)
        made.listen_channels = sorted({*made.listen_channels, name})
        _channels.inject_channel_trigger(
            made.agent,
            subscriber_id=record_key(made),
            channel_name=name,
            registry=channels,
            ignore_sender_id=cid,
        )


def _say(engine: "Terrarium", creature: Creature, text: str) -> None:
    """Send what the user wrote to ``creature``, which a running turn takes up."""
    if not text.strip():
        return
    entry = {"id": uuid4().hex, "content": text.strip()}
    send_kept(creature, [entry], partial(engine.wake, creature))


__all__ = ["bud", "folder_of", "name_for", "refusal", "why_same_folder"]
