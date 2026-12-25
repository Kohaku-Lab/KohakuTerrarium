"""Pure agent-touching helpers shared by service.py and studio.sessions.

The :class:`LocalTerrariumService` and the per-creature ``studio.sessions.creature_*``
modules both need to perform the same reads/writes against a live
``Agent`` (scratchpad, triggers, system prompt, plugins, etc.). The
service lives in the terrarium tier and cannot import from studio
(dep-graph tier ordering). Both call into this module so the agent
logic stays consistent in one place.

Every function here takes either:

- an ``Agent`` (most per-creature reads), or
- a :class:`Terrarium` ``engine`` + ``creature_id`` (when the resolution
  step matters — e.g. chat history reaches the agent's session_store
  AND the engine's lifecycle-attached store as a fallback).

No function in this module imports from ``studio`` or ``api``.
"""

import asyncio
import os
import time
from pathlib import Path
from typing import Any

import kohakuterrarium.terrarium.channels.channels as _terrarium_channels
import kohakuterrarium.terrarium.graph.topology as _terrarium_topology
import kohakuterrarium.terrarium.graph.snapshot as _terrarium_topology_snap
from kohakuterrarium.core.agent.tools.options import (
    agent_get_tool_options,
    agent_set_tool_options,
    agent_tool_inventory,
)
from kohakuterrarium.core.config.attention import without_time
from kohakuterrarium.session.conversation.continuation import (
    encode_branch_view,
    selected_branch_view,
)
from kohakuterrarium.core.jobs.output import job_output
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.modules.trigger.times import time_of
from kohakuterrarium.session.command_answers import keep_answer
from kohakuterrarium.session.history.replay import project_branch_metadata
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.attention.earlier import give_earlier
from kohakuterrarium.terrarium.creature.naming import as_member, record_key, root_id
from kohakuterrarium.session.readonly.live import read_beside
from kohakuterrarium.session.resume.staged import sent_name
from kohakuterrarium.terrarium.service.command_inventory import build_command_inventory
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from kohakuterrarium.terrarium.session.reading import readable_store
from kohakuterrarium.terrarium.session.shown_name import shown_name
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.terrarium.graph.topology import GraphTopology
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.wording.language import DEFAULT
from kohakuterrarium.utils.logging import get_logger

command_words = deferred_module("kohakuterrarium.builtins.command_words")
get_builtin_user_command = deferred(
    "kohakuterrarium.builtins.user_commands:get_builtin_user_command"
)

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Env / system prompt / working dir
# ---------------------------------------------------------------------------

_REDACTED_KEYS = ("API_KEY", "TOKEN", "SECRET", "PASSWORD", "AUTH")


def _redact_env() -> dict[str, str]:
    """Subset of os.environ safe to surface to the UI."""
    out: dict[str, str] = {}
    for k, v in os.environ.items():
        upper = k.upper()
        if any(s in upper for s in _REDACTED_KEYS):
            continue
        out[k] = v
    return out


def agent_env(agent: Any) -> dict[str, Any]:
    # The working directory lives on ``agent.executor._working_dir`` (or
    # the workspace helper) — never on a bare ``agent._working_dir``.
    # Resolve it the same way ``agent_working_dir`` does so the ``/env``
    # and ``/working-dir`` accessors can never disagree.
    pwd = agent_working_dir(agent) or os.getcwd()
    return {"pwd": str(pwd), "env": _redact_env()}


def agent_system_prompt(agent: Any) -> dict[str, str]:
    return {"text": agent.get_system_prompt()}


def agent_working_dir(agent: Any) -> str:
    ws = getattr(agent, "workspace", None)
    if ws is None:
        return str(getattr(agent.executor, "_working_dir", ""))
    return ws.get()


def agent_set_working_dir(agent: Any, new_path: str) -> str:
    ws = getattr(agent, "workspace", None)
    if ws is None:
        raise RuntimeError("agent has no workspace helper")
    return ws.set(new_path)


# ---------------------------------------------------------------------------
# Triggers
# ---------------------------------------------------------------------------


def agent_triggers(agent: Any) -> list[dict[str, Any]]:
    """What wakes the creature; ``time`` says when for those that go by a clock."""
    tm = getattr(agent, "trigger_manager", None)
    if tm is None:
        return []
    return [
        {
            "trigger_id": info.trigger_id,
            "trigger_type": info.trigger_type,
            "running": info.running,
            "created_at": info.created_at.astimezone().isoformat(),
            "next_at": tm.next_at(tm.get_trigger(info.trigger_id)),
            "time": time_of(tm.get_trigger(info.trigger_id)),
            "prompt": getattr(tm.get_trigger(info.trigger_id), "prompt", None) or "",
        }
        for info in tm.list()
    ]


# ---------------------------------------------------------------------------
# Slash-command dispatch — built-in user_commands registry.
# Mirrors ``studio.sessions.creature_command.execute_command`` but
# without the studio tier dep so service.py can call it directly.
# ---------------------------------------------------------------------------


def member_to_wire(
    engine: Terrarium, graph_id: str, creature_id: str, channel: str, direction: str
) -> Creature:
    """The creature a listen or send edge is for, once all that is named exists.

    ``creature_id == "root"`` is the graph's privileged creature.
    """
    graph = engine.get_graph(graph_id)
    if creature_id == "root":
        creature_id = _root_id(engine, graph)
        if not creature_id:
            raise KeyError(f"session {graph_id!r} has no privileged creature")
    if creature_id not in graph.creature_ids:
        raise KeyError(f"creature {creature_id!r} not in session {graph_id!r}")
    if channel not in graph.channels:
        raise KeyError(f"channel {channel!r} not in session {graph_id!r}")
    if direction not in ("listen", "send"):
        raise ValueError(f"direction must be 'listen' or 'send', got {direction!r}")
    return engine.get_creature(creature_id)


def wire_creature_on_engine(
    engine: Terrarium, graph_id: str, creature_id: str, channel: str, direction: str
) -> None:
    """Give a single creature a listen / send edge on a channel of its graph.

    Pure engine-level op: mutates topology state, registers the channel
    trigger, and updates the creature's ``listen_channels`` /
    ``send_channels`` lists.  ``channels.lifecycle.unwire_creature`` takes
    an edge away.
    """
    _channels = _terrarium_channels
    _topo = _terrarium_topology

    creature = member_to_wire(engine, graph_id, creature_id, channel, direction)
    creature_id, graph = creature.creature_id, engine.get_graph(graph_id)
    if direction == "listen":
        _topo.set_listen(engine._topology, creature_id, channel, listening=True)
        env = engine._environments.get(graph_id)
        registry = getattr(env, "shared_channels", None) if env is not None else None
        if registry is None:
            raise KeyError(f"session {graph_id!r} has no shared channel registry")
        _channels.register_channel_in_environment(
            registry, graph.channels[channel], engine=engine, graph_id=graph_id
        )
        _channels.inject_channel_trigger(
            creature.agent,
            subscriber_id=record_key(creature),
            channel_name=channel,
            registry=registry,
            ignore_sender=creature.name,
            ignore_sender_id=creature.creature_id,
        )
        if channel not in creature.listen_channels:
            creature.listen_channels.append(channel)
            give_earlier(engine, creature, channel)
    else:
        _topo.set_send(engine._topology, creature_id, channel, sending=True)
        if channel not in creature.send_channels:
            creature.send_channels.append(channel)

    # Emit TOPOLOGY_CHANGED so engine subscribers (notably the runtime
    # graph prompt block) refresh the affected creature's listen/send
    # lists.  Graph membership doesn't change here, so the delta kind is
    # "nothing" — listeners only care that the wire surface changed.
    engine._emit(
        EngineEvent(
            kind=EventKind.TOPOLOGY_CHANGED,
            creature_id=creature_id,
            graph_id=graph_id,
            payload={
                "kind": "nothing",
                "old_graph_ids": [graph_id],
                "new_graph_ids": [graph_id],
                "affected": [creature_id],
            },
        )
    )
    # Resume needs the post-mutation snapshot to replay this wire.
    _terrarium_topology_snap.snapshot(engine, graph_id)


def agent_command_inventory(agent: Any) -> dict[str, Any]:
    """Return the live command and skill inventory for one agent."""
    return build_command_inventory(agent).to_dict()


def find_user_command(agent: Any, name: str) -> Any | None:
    """Return the command a name or alias means on ``agent``.

    The agent's live registry is first, so a declared override of a built-in holds.
    """
    lister = getattr(agent, "list_user_commands", None)
    registry = lister() if callable(lister) else {}
    if name in registry:
        return registry[name]
    for candidate in registry.values():
        if name in (getattr(candidate, "aliases", None) or []):
            return candidate
    return get_builtin_user_command(name)


async def agent_execute_command(
    agent: Any,
    command: str,
    args: str = "",
    *,
    service: Any = None,
    engine: Any = None,
    creature_id: str | None = None,
    principal: str = "user:local",
    is_operator: bool = False,
    folders: OpenFolders | None = None,
    language: str = DEFAULT,
    typed: str = "",
) -> dict[str, Any]:
    """Run a slash command against ``agent`` with a trusted context.

    The agent's LIVE aggregated registry decides what a name means, so
    plugin-contributed commands (e.g. ``/goal``) are reachable over web/Lab.
    The trusted context DTO (service / engine / focused creature / principal /
    operator) rides in ``UserCommandContext.extra`` so Drive-aware commands can
    act; the caller derives ``principal`` / ``is_operator`` from its authenticated
    context and MUST pass ``is_operator`` explicitly; omission means unprivileged.
    A caller limited to ``folders`` cannot run ``closed_to_limited`` commands.
    The answer is in ``language``; for a line ``typed`` into the conversation it stays
    in the session and goes to all who watch it, under the ``answer_id`` that comes back. Raises ``ValueError`` for
    an unknown command name.
    """
    say = command_words.Say(language)
    cmd = find_user_command(agent, command)
    if cmd is None:
        raise ValueError(say("Unknown command: /{name}", name=command))
    if folders is not None and getattr(cmd, "closed_to_limited", False):
        return {
            "command": command,
            "output": "",
            "error": say(
                "Your account is limited on this server and cannot run /{name}.",
                name=command,
            ),
            "success": False,
        }
    lister = getattr(agent, "list_user_commands", None)
    extra: dict[str, Any] = {
        "principal": principal,
        "is_operator": is_operator,
        "command_registry": lister() if callable(lister) else {},
        "terminal": False,
    }
    if folders is not None:
        extra["open_folders"] = folders
    if service is not None:
        extra["service"] = service
    if engine is not None:
        extra["engine"] = engine
    if creature_id is not None:
        extra["creature_id"] = creature_id
    ctx = UserCommandContext(
        agent=agent,
        session=getattr(agent, "session", None),
        extra=extra,
        language=language,
    )
    result = await cmd.execute(args, ctx)
    resp: dict[str, Any] = {
        "command": command,
        "output": result.output,
        "error": result.error,
        "success": result.success,
    }
    if result.data is not None:
        resp["data"] = result.data
    if typed and (answer_id := keep_answer(agent, typed, result, tell=True)):
        resp["answer_id"] = answer_id
    return resp


# ---------------------------------------------------------------------------
# Chat history / branches — touches agent + session_store
# ---------------------------------------------------------------------------


def _read_resumable(store: Any, name: str, live_jobs: set[str]) -> list[dict[str, Any]]:
    return store.get_resumable_events(name, live_job_ids=live_jobs)


def _resumable_events(
    store: Any, name: str, live_jobs: set[str]
) -> list[dict[str, Any]]:
    if store is None:
        return []
    try:
        return _read_resumable(store, name, live_jobs)
    except Exception:
        return []


async def agent_job_output(
    agent: Any, job_id: str, after: int | None = None
) -> dict[str, Any] | None:
    """:func:`job_output` of a tool or sub-agent job; None when the agent knows no such job."""
    for owner in (agent.executor, agent.subagent_manager):
        found = await asyncio.to_thread(job_output, owner.job_store, job_id, after)
        if found is not None:
            return found
    return None


def agent_live_job_ids(agent: Any) -> set[str]:
    """Best-effort union of "still actually running" job ids on an agent.

    ``_direct_job_meta`` only tracks jobs the controller is *currently*
    awaiting in the foreground turn. A background-promoted sub-agent
    (or executor-backed background tool) is dropped from
    ``_direct_job_meta`` the moment it's promoted, even though
    ``subagent_manager`` / ``executor`` still own its live task. Bug 1
    surfaces because ``normalize_resumable_events`` synthesised an
    "Interrupted by session resume" terminal for those background jobs
    — the frontend then rendered the still-live bubble as interrupted.
    Union all three sources so the synthesis only fires for genuinely
    dead jobs.
    """
    live: set[str] = set(getattr(agent, "_direct_job_meta", {}).keys())
    sub_mgr = getattr(agent, "subagent_manager", None)
    if sub_mgr is not None:
        try:
            for status in sub_mgr.get_running_jobs():
                jid = getattr(status, "job_id", None)
                if isinstance(jid, str) and jid:
                    live.add(jid)
        except Exception:  # pragma: no cover - defensive
            pass
    executor = getattr(agent, "executor", None)
    if executor is not None:
        get_running = getattr(executor, "get_running_jobs", None)
        if callable(get_running):
            try:
                for status in get_running():
                    jid = getattr(status, "job_id", None)
                    if isinstance(jid, str) and jid:
                        live.add(jid)
            except Exception:  # pragma: no cover - defensive
                pass
    return live


def agent_background_job_ids(agent: Any) -> set[str]:
    """The live jobs that the turn does not wait for."""
    return agent_live_job_ids(agent) - set(getattr(agent, "_direct_job_meta", {}))


def chat_history_for(engine: Terrarium, creature_id: str) -> dict[str, Any]:
    creature = engine.get_creature(creature_id)
    agent = creature.agent
    live_jobs = agent_live_job_ids(agent)
    # Agent-attached store is primary; the engine's lifecycle-attached
    # store (``_session_stores[graph_id]``) is the fallback for agents
    # that never got an agent-level attach (older terrarium recipes).
    events = _resumable_events(
        getattr(agent, "session_store", None), record_key(creature), live_jobs
    )
    if not events:
        fallback = readable_store(engine, creature.graph_id)
        events = _resumable_events(fallback, record_key(creature), live_jobs)
    return {
        "creature_id": creature_id,
        "session_id": creature.graph_id,
        "messages": list(getattr(agent, "conversation_history", []) or []),
        "events": events,
        "is_processing": bool(agent.is_processing),
        "branch_view": encode_branch_view(selected_branch_view(agent)),
    }


async def _resumable_events_off_loop(
    store: Any, name: str, live_jobs: set[str]
) -> list[dict[str, Any]]:
    """Read resumable events beside the store's own work when it has a worker."""
    if getattr(store, "run", None) is None:
        return _resumable_events(store, name, live_jobs)
    try:
        return await read_beside(store, _read_resumable, name, live_jobs)
    except Exception:
        return []


def _branch_rows(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"turn_index": turn_index, **metadata}
        for turn_index, metadata in project_branch_metadata(events).items()
    ]


async def chat_branches_for(
    engine: Terrarium, creature_id: str
) -> list[dict[str, Any]]:
    """Per-turn branch metadata, read and projected off the event loop."""
    creature = engine.get_creature(creature_id)
    agent = creature.agent
    live_jobs = agent_live_job_ids(agent)
    events = await _resumable_events_off_loop(
        getattr(agent, "session_store", None), record_key(creature), live_jobs
    )
    if not events:
        fallback = readable_store(engine, creature.graph_id)
        events = await _resumable_events_off_loop(
            fallback, record_key(creature), live_jobs
        )
    return await asyncio.to_thread(_branch_rows, events)


# ---------------------------------------------------------------------------
# Attach policies — controller advertises what live streams each
# creature / session supports.  Pure agent + engine introspection.
# ---------------------------------------------------------------------------


def attach_policies_for(engine: Terrarium, creature_id: str) -> list[str]:
    """The live attachments a creature offers; ``KeyError`` when it is unknown."""
    policies: list[str] = ["log", "trace"]
    creature = engine.get_creature(creature_id)
    agent = creature.agent
    inp = getattr(agent, "input_module", None) or getattr(agent, "_input", None)
    if inp is not None:
        policies.insert(0, "io")
    env = engine._environments.get(creature.graph_id)
    if env is not None and env.shared_channels.list_channels():
        policies.append("observer")
    return policies


def session_attach_policies_for(engine: Terrarium, session_id: str) -> list[str]:
    """The live attachments a session offers; ``KeyError`` when it is unknown."""
    policies: list[str] = ["log", "observer", "trace"]
    graph = engine.get_graph(session_id)
    for cid in graph.creature_ids:
        try:
            c = engine.get_creature(cid)
        except KeyError:
            continue
        if getattr(c, "is_privileged", False):
            policies.insert(0, "io")
            break
    return policies


# ---------------------------------------------------------------------------
# Runtime graph snapshot.  Pure engine introspection — same shape the
# graph editor API returns.
# ---------------------------------------------------------------------------


def works_now(creature: Any) -> bool:
    """Whether a creature is in a turn or has a job that runs."""
    agent = creature.agent
    return bool(getattr(agent, "is_processing", False) or agent_live_job_ids(agent))


def build_runtime_graph_snapshot_for(
    engine: Terrarium,
    *,
    meta_lookup: Any = None,
) -> dict[str, Any]:
    """Build a normalized runtime-graph snapshot.

    ``meta_lookup`` is an optional callable ``(graph_id) -> dict``
    returning the studio-layer session metadata (kind / name /
    created_at / config_path / pwd / has_root).  The terrarium tier
    can't reach studio, so callers in api/route layer pass it in.  When
    absent, the snapshot still works — meta fields are filled with
    defaults derived from the graph itself.
    """
    graphs = []
    for graph in engine.list_graphs():
        graphs.append(_graph_to_dict(engine, graph, meta_lookup))
    return {
        "version": int(time.time() * 1000),
        "graphs": graphs,
    }


def saved_session_name(engine: Terrarium, graph_id: str) -> str:
    """Saved-session name a graph records into, or "" when it records nothing.

    The name is the store file's stem without format suffixes, the same key
    the saved-sessions list and viewer routes use.
    """
    store = engine._session_stores.get(graph_id)
    path = getattr(store, "path", "") if store is not None else ""
    if not path:
        return ""
    name = sent_name(path)
    for suffix in (".kohakutr", ".kt"):
        if suffix in name:
            return name[: name.index(suffix)]
    return Path(name).stem


def _known_guests(engine: Terrarium, graph_id: str) -> list[str]:
    """The agents outside KT that have a place in the graph, also those away."""
    store = engine._session_stores.get(graph_id)
    if store is None or getattr(store, "_closed", False):
        return []
    return list(store.guests_noted())


def _graph_to_dict(
    engine: Terrarium,
    graph: GraphTopology,
    meta_lookup: Any = None,
) -> dict[str, Any]:
    creatures = _creatures_for_graph(engine, graph)
    meta = meta_lookup(graph.graph_id) if callable(meta_lookup) else {}
    return {
        "graph_id": graph.graph_id,
        "kind": meta.get("kind") or ("terrarium" if len(creatures) > 1 else "creature"),
        "name": shown_name(engine, graph.graph_id, meta.get("name", "")),
        "created_at": meta.get("created_at", ""),
        "config_path": meta.get("config_path", ""),
        "pwd": meta.get("pwd", ""),
        "has_root": bool(meta.get("has_root", False)),
        "session_name": saved_session_name(engine, graph.graph_id),
        "known_guests": _known_guests(engine, graph.graph_id),
        "creatures": creatures,
        "channels": _channels_for_graph(engine, graph),
        "output_edges": _output_edges_for_graph(engine, graph, creatures),
        "max_creatures": graph.max_creatures,
    }


def _root_id(engine: Terrarium, graph: GraphTopology) -> str:
    """The privileged creature of the graph that ``root`` means, or empty."""
    there = (engine._creatures.get(cid) for cid in graph.resident_ids)
    return root_id(as_member(c) for c in there if c is not None)


def _creatures_for_graph(engine: Terrarium, graph: GraphTopology) -> list[dict]:
    """Serialize the creatures, ``is_root`` on the one that ``root`` means."""
    creatures: list[dict[str, Any]] = []
    raw: list[tuple[str, Any]] = []
    for creature_id in graph.creature_ids:
        try:
            raw.append((creature_id, engine.get_creature(creature_id)))
        except KeyError:
            continue
    lead = _root_id(engine, graph)
    for creature_id, creature in raw:
        status = dict(creature.get_status())
        status["is_privileged"] = bool(getattr(creature, "is_privileged", False))
        status["is_root"] = creature_id == lead
        status["parent_creature_id"] = getattr(creature, "parent_creature_id", None)
        status["graph_id"] = graph.graph_id
        creatures.append(status)
    return creatures


def _channels_for_graph(engine: Terrarium, graph: GraphTopology) -> list[dict]:
    env = engine._environments.get(graph.graph_id)
    registry = getattr(env, "shared_channels", None) if env is not None else None
    names = set(graph.channels)
    if registry is not None:
        names.update(registry.list_channels())
    out: list[dict[str, Any]] = []
    for name in sorted(names):
        topo_info = graph.channels.get(name)
        runtime_channel = registry.get(name) if registry is not None else None
        description = (
            getattr(topo_info, "description", "") if topo_info is not None else ""
        )
        history = list(getattr(runtime_channel, "history", []) or [])
        out.append(
            {
                "name": name,
                "type": "broadcast",
                "description": description or "",
                "direct": bool(getattr(topo_info, "direct", False)),
                "creator": getattr(topo_info, "creator", None),
                "closed": bool(getattr(topo_info, "closed", False)),
                "attention": without_time(getattr(topo_info, "attention", None)),
                "qsize": int(getattr(runtime_channel, "qsize", 0) or 0),
                "message_count": len(history),
            }
        )
    return out


def _output_edges_for_graph(
    engine: Terrarium,
    graph: GraphTopology,
    creatures: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    edges: list[dict[str, Any]] = []
    for creature in creatures:
        creature_id = creature.get("creature_id") or creature.get("agent_id")
        if not creature_id:
            continue
        try:
            output_edges = engine.list_output_wiring(creature_id)
        except Exception:
            output_edges = []
        for edge in output_edges:
            edge_dict = dict(edge)
            edge_id = edge_dict.get("edge_id") or edge_dict.get("id", "")
            target = edge_dict.get("to", "")
            edge_dict["edge_id"] = edge_id
            edge_dict["from"] = creature_id
            edge_dict["from_name"] = creature.get("name", "")
            edge_dict["to_creature_id"] = _resolve_target_creature_id(
                graph, creatures, target
            )
            edge_dict["graph_id"] = graph.graph_id
            edges.append(edge_dict)
    return edges


def _resolve_target_creature_id(
    graph: GraphTopology,
    creatures: list[dict[str, Any]],
    target: str,
) -> str:
    if not target:
        return ""
    by_id = {
        c.get("creature_id") or c.get("agent_id"): c
        for c in creatures
        if c.get("creature_id") or c.get("agent_id")
    }
    if target in by_id:
        return target
    for creature in creatures:
        creature_id = creature.get("creature_id") or creature.get("agent_id") or ""
        if target == creature.get("name"):
            return creature_id
        if target == "root" and creature.get("is_root"):
            return creature_id
    if target in graph.creature_ids:
        return target
    return ""


def normalize_command_args(args: str | dict[str, Any] | None) -> str:
    """Coerce ``execute_command`` args to the canonical ``str`` form.

    The HTTP schema uses ``args: str = ""`` (e.g. ``"--flag value"``).
    Programmatic Python callers occasionally pass a dict; we accept
    both shapes consistently across LocalImpl, RemoteImpl, and the
    worker adapter so a dict-arg call doesn't silently degrade to an
    empty string on the wire path.
    """
    if args is None:
        return ""
    if isinstance(args, str):
        return args
    if isinstance(args, dict):
        # Preferred convention: ``{"args": "..."}`` (back-compat).
        # Coerce the canonical value to ``str`` so an int / bool /
        # other primitive doesn't get silently re-routed through the
        # key=value fallback (which would produce ``"args=42"`` for
        # ``{"args": 42}`` — semantically different from passing
        # ``"42"`` directly).
        if "args" in args:
            return str(args["args"])
        return " ".join(f"{k}={v}" for k, v in args.items())
    return str(args)


__all__ = [
    "agent_env",
    "agent_execute_command",
    "agent_background_job_ids",
    "agent_live_job_ids",
    "agent_get_module_options",
    "agent_get_native_tool_options",
    "agent_get_plugin_options",
    "agent_get_tool_options",
    "agent_list_modules",
    "agent_list_plugins",
    "agent_native_tool_inventory",
    "agent_plugin_inventory",
    "agent_set_module_options",
    "agent_set_native_tool_options",
    "agent_set_plugin_options",
    "agent_set_tool_options",
    "agent_set_working_dir",
    "agent_system_prompt",
    "agent_toggle_module",
    "agent_toggle_plugin",
    "agent_tool_inventory",
    "agent_triggers",
    "agent_working_dir",
    "attach_policies_for",
    "build_runtime_graph_snapshot_for",
    "works_now",
    "chat_branches_for",
    "chat_history_for",
    "normalize_command_args",
    "session_attach_policies_for",
]
