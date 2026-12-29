"""CLI run command — launch a creature or recipe via the Terrarium engine.

A solo creature is added as a 1-creature graph with ``is_privileged=True``
so the user-facing creature has the full ``group_*`` tool surface. A
recipe is applied via :meth:`Terrarium.apply_recipe` and the privileged
root (declared via the recipe's ``root:``) hosts the user's TUI focus.

Both paths use the Terrarium engine. The full-screen engine TUI is the
default graph-aware surface; ``--mode cli`` mounts the rich inline CLI
for a focused single-creature stream.
"""

import asyncio
import sys
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from kohakuterrarium.builtins.prompt_line import prompt_line
from kohakuterrarium.cli.leaving import Leaving
from kohakuterrarium.cli.packages.nearby import tell_meant
from kohakuterrarium.terminal.select.picker import pick_runnable
from kohakuterrarium.cli.run.piped_input import (
    PipedRun,
    open_engine_commands,
    read_lines,
    stdin_is_piped,
)
from kohakuterrarium.cli.notes import (
    packages_watched,
    tell_config_notes,
    tell_guards,
    tell_places,
    warn,
)
from kohakuterrarium.cli.run.reaching import reach_or_ask
from kohakuterrarium.cli.run.recipe_terminal import (
    let_person_talk,
    person_at_terminal,
    talk_plainly,
)
from kohakuterrarium.cli.run.end import RunEnd
from kohakuterrarium.cli.run.questions import TypedAnswers, answers_by_typing
from kohakuterrarium.cli.session_file import session_dir
from kohakuterrarium.cli.stopped import STOPPED, StoppedRun
from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.saved import placed_as
from kohakuterrarium.llm.profiles.resolve import check_picked_model, choose_login_of
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.studio.hooks import register_group_hooks
from kohakuterrarium.studio.node.project_servers import follow_projects
from kohakuterrarium.terrarium.config import is_recipe, load_terrarium_config
from kohakuterrarium.terrarium.creature.naming import as_member, record_key, root_id
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import (
    configure_utf8_stdio,
    disable_stderr_logging,
    enable_stderr_logging,
    get_logger,
    set_level,
)
from kohakuterrarium.utils.process.limits import lift_process_limits
from kohakuterrarium.utils.process.startup_trace import mark as mark_startup
from kohakuterrarium.terminal.launch.ktui_support import (
    goes_on_in_server,
    ktui_unavailable,
    typed_session,
)
from kohakuterrarium.builtins.inputs.terminal import (
    reads_terminal,
    replace_input,
)

watched = deferred("kohakuterrarium.hosting.loop_watchdog:watched")
TaskRun = deferred("kohakuterrarium.cli.task.work:TaskRun")
wait_only_if_set = deferred("kohakuterrarium.core.recovery.outage:wait_only_if_set")

logger = get_logger(__name__)

if TYPE_CHECKING:
    from kohakuterrarium.cli.run.approvals import TerminalApprovals
    from kohakuterrarium.session.store import SessionStore
    from kohakuterrarium.terrarium.engine.engine import Terrarium


def run_agent_cli(
    agent_path: str,
    log_level: str | None,
    session: str | None = None,
    io_mode: str | None = None,
    llm: str | None = None,
    log_stderr: str = "auto",
    extra_creatures: list[str] | None = None,
    extra_channels: list[str] | None = None,
    task: Task | None = None,
    at: str | None = None,
    package_tools: bool = False,
) -> int:
    """Run a creature or recipe from the CLI through the engine.

    ``at`` names another place where the tools work, of every creature that says none
    itself; it is reached before anything starts. ``package_tools`` lets tools of packages
    that say nothing of their place run on this computer all the same.

    ``task`` gives the creature, or the root of a recipe, that input and exits once
    its team has nothing left to do: the reply goes to stdout, everything else to
    stderr, and the exit code says how it ended (see ``task.work``, ``stopped``).

    ``io_mode`` is an *override* — when given, it replaces the focus
    creature's configured input/output modules with a user-facing
    shell:

    - ``"tui"``: Textual full-screen TUI with one tab per creature
      and one ``#channel`` tab per shared channel.
    - ``"cli"``: prompt-toolkit inline rich CLI. Single creature
      focus, output streams to scrollback.
    - ``"plain"``: typed or piped lines in, text out, and no interface.
    - ``"none"``: explicit "don't override anything" — same as
      omitting ``--mode``.

    When ``io_mode`` is omitted, the creature's configured IO
    modules drive the run. This is the path long-running headless
    background agents (Discord bot, webhook listener, custom polling
    input, etc.) depend on — overriding their IO with a TUI breaks
    them. Don't pass ``--mode`` and the engine just lets them run.
    A recipe nothing wakes by itself lets a person at the terminal
    talk to its root (see ``recipe_terminal``). Without a terminal the lines
    of standard input are what a person would type, and their end ends the
    run (see ``piped_input``): 0, or 1 when a turn failed.

    The log goes to its file. ``log_stderr="auto"`` shows it in the terminal too
    when ``log_level`` was given; without one only errors are shown, until
    somebody reads the answers there.

    ``extra_creatures`` and ``extra_channels`` let callers compose an
    ad-hoc team on the command line:

        kt run general --add critic --add planner --channel reviews

    Each ``--add`` spawns a privileged creature into the same
    graph; each ``--channel`` declares a shared channel and wires
    every creature as both listener and sender.
    """
    configure_utf8_stdio(log=True)
    lift_process_limits(log=True)
    set_level(log_level or "INFO")
    # Stderr logging would corrupt prompt-toolkit's redraw region —
    # only enable it when the chosen surface leaves the terminal free.
    overlay_owns_terminal = io_mode in ("tui", "cli", "ktui")
    show_log = log_stderr == "on" or (
        log_stderr == "auto" and not overlay_owns_terminal
    )
    only_errors = show_log and log_stderr == "auto" and log_level is None
    if show_log:
        enable_stderr_logging("ERROR" if only_errors else log_level or "INFO")

    if io_mode == "ktui" and (missing := ktui_unavailable()):
        print(missing, file=sys.stderr)
        return 1

    try:
        path = resolve_any_path(agent_path)
    except (FileNotFoundError, ValueError) as exc:
        _print_error(exc)
        tell_meant(agent_path, "kt ui" if io_mode == "ktui" else "kt run")
        return 1
    if not path.exists():
        print(say("There is nothing at {path}.", path=agent_path), file=sys.stderr)
        tell_meant(agent_path, "kt ui" if io_mode == "ktui" else "kt run")
        return 1
    if task is not None:
        refusal = _task_refusal(io_mode)
        if refusal:
            _print_error(refusal)
            return 2

    stopped = StoppedRun(by_script=task is not None)
    try:
        check_picked_model(llm)
        with stopped.watched(signals=not overlay_owns_terminal):
            run = _run(
                str(path),
                session=session,
                llm=llm,
                io_mode=io_mode,
                extra_creatures=extra_creatures or [],
                extra_channels=extra_channels or [],
                task=task,
                only_errors=only_errors,
                stopped=stopped,
                placed=placed_as(at, package_tools or None),
            )
            return asyncio.run(watched(stopped.ends_with(run)))
    except STOPPED:
        return stopped.told()
    except Exception as exc:
        _print_error(exc)
        if log_stderr != "on":
            # it is on the terminal already; the log file gets the traceback too
            disable_stderr_logging()
        logger.warning("kt run failed", error=str(exc), exc_info=True)
        return 1


def _print_error(error: object) -> None:
    print(say("Error: {error}", error=reason(error)), file=sys.stderr)
    if isinstance(error, LineError) and error.do:
        print(f"\n    {error.do}\n", file=sys.stderr)


def _task_refusal(io_mode: str | None) -> str:
    """Why ``--task`` cannot run with these arguments, or ``""``."""
    if io_mode in ("cli", "tui", "ktui"):
        return f"--task runs without a terminal surface; drop --mode {io_mode}"
    return ""


def resolve_then_run(
    agent_path: str | None,
    *,
    io_mode: str,
    log_level: str = "INFO",
    session: str | None = "__auto__",
    llm: str | None = None,
    log_stderr: str = "auto",
    extra_creatures: list[str] | None = None,
    extra_channels: list[str] | None = None,
    at: str | None = None,
    package_tools: bool = False,
) -> int:
    """Resolve a creature/recipe (or run the startup picker) then run it.

    The shared core behind the ``kt ui`` / ``kt cli`` / ``kt tui`` front doors.
    ``io_mode`` is forced by the caller to ``"ktui"``, ``"cli"`` or ``"tui"``.  When ``agent_path``
    is ``None`` the startup picker runs — which requires an interactive terminal; in a
    non-TTY context we print guidance and return non-zero instead of
    hanging on a picker nobody can drive.
    """
    if agent_path is None:
        if not (is_terminal(sys.stdin) and is_terminal(sys.stdout)):
            print(
                say(
                    "Choosing from a list needs a terminal. Name the creature: {command}",
                    command="kt run @kt-biome/creatures/general",
                )
            )
            return 2
        agent_path = pick_runnable(io_mode)
        if not agent_path:
            return 0
    return run_agent_cli(
        agent_path,
        log_level,
        session=session,
        io_mode=io_mode,
        llm=llm,
        log_stderr=log_stderr,
        extra_creatures=extra_creatures or [],
        extra_channels=extra_channels or [],
        at=at,
        package_tools=package_tools,
    )


async def _run(
    agent_path: str,
    *,
    session: str | None,
    llm: str | None,
    io_mode: str | None,
    extra_creatures: list[str],
    extra_channels: list[str],
    task: Task | None = None,
    only_errors: bool = False,
    stopped: StoppedRun | None = None,
    placed: Mapping[str, Any] = MappingProxyType({}),
) -> int:
    from kohakuterrarium.cli.run.approvals import TerminalApprovals
    from kohakuterrarium.session.store import SessionStore
    from kohakuterrarium.studio.identity.drive_settings import (
        settings as drive_settings,
    )
    from kohakuterrarium.terrarium.engine.engine import Terrarium

    register_group_hooks()
    if task is not None:
        wait_only_if_set()
    pwd = str(Path.cwd())
    from_recipe = is_recipe(agent_path)
    on_screen = io_mode in ("cli", "tui", "ktui")
    approvals = TerminalApprovals(io_mode)
    choose_login_of(llm)
    if placed.get("works_at"):
        await reach_or_ask(placed["works_at"])

    # Resolve node-local Drive settings once; absent or disabled settings keep
    # the engine Drive-free.
    drive_kwargs = drive_settings.resolve_drive_kwargs()
    surface = io_mode or "configured"
    mark_startup("engine_create_begin", surface=surface)
    plain = task is None and io_mode == "plain"
    lines = task is None and io_mode in (None, "none", "plain")
    piped = lines and stdin_is_piped()
    typed = lines and not piped and person_at_terminal()
    asks: TypedAnswers | None = None
    answers: asyncio.Task[None] | None = None
    waiting_members: list[str] = []
    piped_run: PipedRun | None = None
    task_run: "TaskRun | None" = None
    notes = sys.stderr if task is not None or piped else sys.stdout
    async with (
        RunEnd(notes) as run_end,
        Leaving() as leaving,
        packages_watched(task is None and io_mode != "ktui"),
        follow_projects(Terrarium(pwd=pwd, **drive_kwargs)) as engine,
    ):
        mark_startup("engine_entered", surface=surface)
        store: SessionStore | None = None
        focus_creature_id = ""

        if from_recipe:
            cfg = load_terrarium_config(agent_path)
            if task is not None and task.foreground:
                for part in (*cfg.creatures, *filter(None, (cfg.root,))):
                    part.config_data = {**part.config_data, "background_jobs": False}
            # Interactive runs defer missing model credentials so the user can
            # rebind the model from the active surface.
            talk = plain or (io_mode is None and (piped or typed))
            member_ids: list[str] = []
            graph = await engine.apply_recipe(
                cfg,
                pwd=pwd,
                llm=llm,
                strict=False,
                start=not (talk or on_screen or task is not None),
                created_ids=member_ids,
                **placed,
            )
            focus_creature_id = _pick_focus_creature(engine, graph.graph_id)
            graph_id = graph.graph_id
            members = [engine.get_creature(member) for member in member_ids]
            focus = engine.get_creature(focus_creature_id)
            if task is not None:
                task_run = TaskRun(engine, focus, task)
                for one in members:
                    task_run.take_in(one)
            if talk:
                if plain:
                    talk_plainly(focus.agent)
                else:
                    let_person_talk(members, focus, agent_path, piped=piped)
                open_engine_commands(engine, focus)
            if session is not None:
                store = await _attach_session_store(
                    engine,
                    graph_id=graph_id,
                    session=session,
                    config_path=agent_path,
                    config_type="terrarium",
                )
        else:
            build_input: Any = agent_path
            if task is not None and task.foreground:
                build_input = load_agent_config(agent_path)
                build_input.background_jobs = False
            creature = await engine.add_creature(
                build_input,
                llm=llm,
                pwd=pwd,
                is_privileged=True,
                # Interactive runs allow model binding repair at runtime;
                # a task has nobody to repair it.
                strict=task is not None,
                # Terminal-owning surfaces must replace CLIInput before startup;
                # otherwise both consumers race for stdin. A person at the terminal
                # can answer its questions from the first one on.
                # Piped lines are all there at once: read them when the team is complete.
                # A task starts below, when its notes have somebody who prints them.
                start=not (on_screen or piped or plain or typed or task is not None),
                # A task is the only input and its reply is printed once at the
                # end: the configured input and default output stay unmounted.
                io="headless" if task is not None else "config",
                **placed,
            )
            focus_creature_id = creature.creature_id
            graph_id = creature.graph_id
            if task is not None:
                task_run = TaskRun(engine, creature, task)
                await engine.start(focus_creature_id)
            if plain:
                talk_plainly(creature.agent)
            if piped:
                waiting_members = [focus_creature_id]
            elif task is None and not on_screen:
                open_engine_commands(engine, creature)
            mark_startup(
                "creature_added",
                surface=surface,
                creature_id=focus_creature_id,
                graph_id=graph_id,
            )
            if session is not None:
                store = await _attach_session_store(
                    engine,
                    graph_id=graph_id,
                    session=session,
                    config_path=agent_path,
                    config_type="agent",
                )

        await approvals.apply_to_graph(engine, graph_id)
        if typed and answers_by_typing(focus := engine.get_creature(focus_creature_id)):
            asks = TypedAnswers(engine, focus)
            answers = asyncio.create_task(asks.follow())
        if from_recipe and (talk or on_screen or task is not None):
            if piped:
                waiting_members = member_ids
            else:
                for member in member_ids:
                    await engine.start(member)
        elif not from_recipe and (plain or typed) and not piped:
            await engine.start(focus_creature_id)

        await _apply_cli_topology(
            engine,
            graph_id=graph_id,
            pwd=pwd,
            llm=llm,
            extra_creatures=extra_creatures,
            extra_channels=extra_channels,
            approvals=approvals,
            task_run=task_run,
            placed=placed,
        )
        if from_recipe or extra_creatures:
            await engine.enroll_members(graph_id)
        if store is not None:
            run_end.ready(engine, graph_id)
        if io_mode != "ktui":
            tell_config_notes(engine.list_creatures())
            tell_guards(engine.list_creatures())
            if task is None and not on_screen:
                tell_places(engine.list_creatures())
            prompt_line.again()
        if only_errors and (
            task is not None
            or reads_terminal(engine.get_creature(focus_creature_id).agent.input)
        ):
            # What goes wrong from here on is part of the answers.
            disable_stderr_logging()
        if waiting_members:
            focus = engine.get_creature(focus_creature_id)
            if reads_terminal(focus.agent.input):
                read_lines(focus.agent)
                open_engine_commands(engine, focus)
                wait_only_if_set(c.agent.outage for c in engine.list_creatures())
                piped_run = PipedRun(engine, focus)
                if stopped is not None:
                    stopped.by_script = True
            for member in waiting_members:
                await engine.start(member)

        try:
            if task_run is not None:
                path = Path(store.path) if store is not None else None
                return await task_run.done(path)
            if piped_run is not None:
                return await piped_run.wait()
            if io_mode == "cli":
                from kohakuterrarium.terminal.launch.rich import (
                    run_engine_with_rich_cli,
                )

                mark_startup(
                    "surface_run_begin",
                    surface="cli",
                    creature_id=focus_creature_id,
                )
                await run_engine_with_rich_cli(engine, focus_creature_id, store)
            elif io_mode == "ktui":
                from kohakuterrarium.terminal.launch.ktui import (
                    run_engine_with_ktui,
                )

                mark_startup(
                    "surface_run_begin",
                    surface="ktui",
                    creature_id=focus_creature_id,
                )
                await run_engine_with_ktui(engine, focus_creature_id, store)
            elif io_mode == "tui":
                from kohakuterrarium.terminal.launch.tui import run_engine_with_tui

                mark_startup(
                    "surface_run_begin",
                    surface="tui",
                    creature_id=focus_creature_id,
                )
                await run_engine_with_tui(engine, focus_creature_id, store)
            else:
                # Configured I/O owns the lifecycle; keep the event loop alive
                # until the creature stops, a person leaves or Ctrl-C.
                creature = engine.get_creature(focus_creature_id)
                logger.info(
                    "kt run — creature using configured IO",
                    creature_id=focus_creature_id,
                    creature_name=creature.name,
                )
                at_terminal = person_at_terminal()
                while creature.is_running:
                    if at_terminal and creature.input_finished:
                        break
                    await asyncio.sleep(1)
        finally:
            if asks is not None and answers is not None:
                asks.end()
                answers.cancel()
            if store is not None:
                if not goes_on_in_server():
                    removable = session == "__auto__"
                    await run_end.leave(engine, graph_id, store, removable)
            if on_screen:
                leaving.begin()
        return 0


async def _apply_cli_topology(
    engine: "Terrarium",
    *,
    graph_id: str,
    pwd: str,
    llm: str | None,
    extra_creatures: list[str],
    extra_channels: list[str],
    approvals: "TerminalApprovals | None" = None,
    task_run: "TaskRun | None" = None,
    placed: Mapping[str, Any] = MappingProxyType({}),
) -> None:
    """Compose the on-the-fly team described by ``--add`` / ``--channel``.

    Spawned creatures join the existing ``graph_id`` so they share the
    session store and channel registry. Channels are declared
    graph-wide; every creature in the graph (including the original)
    is wired as both listener and sender, matching what the user
    typically wants when assembling an ad-hoc review/peer setup from
    the command line. An added creature that would read the terminal gets no input: the
    keyboard stays with the creature the run started with.
    """
    if not extra_creatures and not extra_channels:
        return
    import kohakuterrarium.terrarium.channels.channels as channels
    import kohakuterrarium.terrarium.graph.topology as topology

    for cfg_path in extra_creatures:
        try:
            added = await engine.add_creature(
                cfg_path,
                graph=graph_id,
                pwd=pwd,
                llm=llm,
                strict=False,
                start=False,
                **placed,
            )
            if reads_terminal(added.agent.input):
                replace_input(added.agent)
            if task_run is not None:
                task_run.take_in(added)
            if approvals is not None:
                await approvals.apply(engine, [added.creature_id])
            await engine.start(added)
        except Exception as exc:
            logger.warning(
                "kt run --add failed", config=cfg_path, error=str(exc), exc_info=True
            )
            warn(say("--add {name}: {error}", name=cfg_path, error=reason(exc)))
    for ch_name in extra_channels:
        try:
            await engine.add_channel(graph_id, ch_name)
        except Exception as exc:
            logger.warning(
                "kt run --channel failed",
                channel=ch_name,
                error=str(exc),
                exc_info=True,
            )
            warn(say("--channel {name}: {error}", name=ch_name, error=reason(exc)))
            continue
        graph = engine.get_graph(graph_id)
        for cid in graph.creature_ids:
            try:
                topology.set_listen(engine._topology, cid, ch_name, listening=True)
                topology.set_send(engine._topology, cid, ch_name, sending=True)
                creature = engine.get_creature(cid)
                env = engine._environments.get(graph_id)
                if env is None:
                    continue
                channels.inject_channel_trigger(
                    creature.agent,
                    subscriber_id=record_key(creature),
                    channel_name=ch_name,
                    registry=env.shared_channels,
                    ignore_sender=creature.name,
                    ignore_sender_id=creature.creature_id,
                )
                if ch_name not in creature.listen_channels:
                    creature.listen_channels.append(ch_name)
                if ch_name not in creature.send_channels:
                    creature.send_channels.append(ch_name)
            except Exception as exc:
                logger.warning(
                    "wire on --channel failed",
                    channel=ch_name,
                    creature=cid,
                    error=str(exc),
                    exc_info=True,
                )


def _pick_focus_creature(engine: "Terrarium", graph_id: str) -> str:
    """Return the creature_id the TUI should focus on.

    The graph's root, else its privileged creature, else its first one.
    """
    ids = engine.get_graph(graph_id).creature_ids
    members = [c for c in engine.list_creatures() if c.creature_id in ids]
    if lead := root_id(as_member(c) for c in members if not is_guest(c)):
        return lead
    if members:
        return members[0].creature_id
    raise RuntimeError(f"graph {graph_id!r} has no creatures to focus on")


async def _attach_session_store(
    engine: "Terrarium",
    *,
    graph_id: str,
    session: str,
    config_path: str,
    config_type: str,
) -> "SessionStore":
    """Attach a session store to ``graph_id`` and return it.

    ``config_type`` is written after attachment because graph shape alone
    cannot distinguish a one-creature recipe from a solo creature, while resume
    still needs the recipe type to rebuild topology.
    """
    if session == "__auto__":
        session_root = session_dir()
        session_root.mkdir(parents=True, exist_ok=True)
        session_file = session_root / f"{graph_id}_{uuid4().hex[:8]}.kohakutr"
    else:
        session_file = Path(session)
        if session_file.is_file() and session_file.stat().st_size:
            command = f"kt resume {typed_session(session_file, session_dir())}"
            text = "There is a session in this file already. This run starts anew in it; to go on with it: {command}"
            print(say(text, command=command), file=sys.stderr)

    await engine.attach_session(graph_id, session_file)
    store = engine._session_stores[graph_id]
    if config_path and not store.meta.get("config_path"):
        store.meta["config_path"] = config_path
    if config_type in ("agent", "terrarium"):
        store.meta["config_type"] = config_type
    return store
