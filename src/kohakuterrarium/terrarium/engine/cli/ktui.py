"""Engine launcher for ``--mode ktui``: the kohakutui terminal front end.

Every creature in the focus creature's graph is attached to one :class:`KtuiShell`. The focus
creature's input is replaced by :class:`KtuiInput` before it starts when its configured input
reads the terminal, and stays replaced: the creature stops it with itself. Other inputs
(Discord, webhooks) keep running. Pending resume events are replayed into the focus view, and
the session store is flushed on the way out.
"""

import os

from kohakuterrarium.builtins.ktui.config import KtuiConfig
from kohakuterrarium.builtins.ktui.input import KtuiInput
from kohakuterrarium.builtins.ktui.shell import KtuiShell
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.engine.cli.ktui_support import (
    RENDERER_ENV,
    request_creature,
    request_session,
    take_next_draft,
)
from kohakuterrarium.terrarium.engine.cli.terminal_input import (
    reads_terminal,
    replace_input,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.startup_trace import mark as mark_startup

logger = get_logger(__name__)


async def run_engine_with_ktui(
    engine: Terrarium,
    focus_creature_id: str,
    store: SessionStore | None = None,
    renderer: str | None = None,
) -> bool:
    """Runs ktui on the engine until the user leaves; ``renderer`` overrides the saved one.

    Returns whether a message the user sent still waits for a model.
    """
    config = KtuiConfig.load()
    renderer = renderer or os.environ.get(RENDERER_ENV)
    if renderer:
        config.renderer = renderer
        config.normalized()

    focus = engine.get_creature(focus_creature_id)
    graph = [c for c in engine.list_creatures() if c.graph_id == focus.graph_id]
    agent = focus.agent
    if not focus.is_running and reads_terminal(agent.input):
        replace_input(agent, KtuiInput())

    shell = KtuiShell(engine, focus_creature_id, config)
    for creature in [focus, *(c for c in graph if c is not focus)]:
        shell.attach(creature)

    # from here nothing prints over the UI: stray output and warnings go to the Logs tab
    shell.chrome.capture()
    try:
        if not focus.is_running:
            await engine.start(focus)
        mark_startup(
            "ktui_creature_started", surface="ktui", creature_id=focus_creature_id
        )

        # every attached creature's saved history goes into its own view: the focus one once
        # the terminal is ours, the others now (unfocused views keep it until shown)
        pending = getattr(agent, "_pending_resume_events", None)
        agent._pending_resume_events = None
        for entry in shell.entries.values():
            other = entry.agent
            history = getattr(other, "_pending_resume_events", None)
            if other is not agent and history:
                other._pending_resume_events = None
                await entry.output.on_resume(history)
        shell.draft = take_next_draft()
        await shell.run(resume_events=pending or None)
        if shell.next_session:
            request_session(shell.next_session)
        if shell.next_creature:
            request_creature(shell.next_creature, shell.draft, shell.next_folder)
        return shell.setup.holds_messages
    finally:
        shell.chrome.release()
        if store is not None:
            try:
                store.flush()
            except Exception as exc:
                logger.warning(
                    "ktui session store flush failed", error=str(exc), exc_info=True
                )
