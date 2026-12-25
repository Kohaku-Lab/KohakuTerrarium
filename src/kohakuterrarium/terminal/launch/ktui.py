"""Engine launcher for ``--mode ktui``: the kohakutui terminal front end.

Every creature in the focus creature's graph is attached to one :class:`KtuiShell`. The focus
creature's input is replaced by :class:`KtuiInput` before it starts when its configured input
reads the terminal, and stays replaced: the creature stops it with itself. Other inputs
(Discord, webhooks) keep running. Pending resume events are replayed into the focus view, and
the session store is flushed on the way out.
"""

from kohakuterrarium.builtins.inputs.terminal import (
    reads_terminal,
    replace_input,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terminal.ktui.history.turns import saved_part
from kohakuterrarium.terminal.ktui.input import KtuiInput
from kohakuterrarium.terminal.ktui.settings.remembered import KtuiConfig
from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell
from kohakuterrarium.terminal.launch.ktui_support import (
    keep_full_screen,
    request_creature,
    request_in_server,
    request_session,
    request_there,
    take_full_screen,
    take_next_draft,
    take_next_note,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.startup_trace import mark as mark_startup
from kohakuterrarium.utils.switches import RENDERER

logger = get_logger(__name__)


async def run_engine_with_ktui(
    engine: Terrarium,
    focus_creature_id: str,
    store: SessionStore | None = None,
    renderer: str | None = None,
) -> None:
    """Runs ktui on the engine until the user leaves; ``renderer`` overrides the saved one."""
    config = KtuiConfig.load()
    config.speak()
    renderer = renderer or RENDERER.read()
    if renderer:
        config.renderer = renderer
        config.normalized()

    focus = engine.get_creature(focus_creature_id)
    graph = [c for c in engine.list_creatures() if c.graph_id == focus.graph_id]
    agent = focus.agent
    if not focus.is_running and reads_terminal(agent.input):
        replace_input(agent, KtuiInput())

    full_screen = take_full_screen() and config.renderer == "hybrid"
    shell = KtuiShell(engine, focus_creature_id, config, full_screen=full_screen)
    for creature in [focus, *(c for c in graph if c is not focus)]:
        entry = shell.attach(creature)
        entry.view.wait_for(creature.agent.waiting_events)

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
        saved = await saved_part(agent)
        for entry in shell.entries.values():
            if entry.agent is not agent:
                part = await saved_part(entry.agent)
                if part is not None:
                    entry.output.on_saved(part)
        shell.draft, shell.opening_note = take_next_draft(), take_next_note()
        await shell.run(saved=saved)
        if (
            shell.next_session
            or shell.next_creature
            or shell.next_in_server
            or shell.next_there
        ):
            keep_full_screen(shell.mode == "fullscreen")
        if shell.next_session:
            request_session(shell.next_session)
        if shell.next_in_server:
            request_in_server(*shell.next_in_server)
        if shell.next_there:
            request_there(*shell.next_there)
        if shell.next_creature:
            request_creature(shell.next_creature, shell.draft, shell.next_folder)
    finally:
        shell.chrome.release()
        if store is not None:
            try:
                store.flush()
            except Exception as exc:
                logger.warning(
                    "ktui session store flush failed", error=str(exc), exc_info=True
                )
