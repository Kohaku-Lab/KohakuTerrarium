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
import math
import os
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from kohakuterrarium.cli.picker import pick_runnable
from kohakuterrarium.cli.recipe_terminal import let_person_talk, person_at_terminal
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.llm.profiles.resolve import choose_login_of
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.studio.hooks import register_group_hooks
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.fd_limit import raise_fd_limit
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import (
    configure_utf8_stdio,
    enable_stderr_logging,
    get_logger,
    set_level,
)
from kohakuterrarium.utils.startup_trace import mark as mark_startup
from kohakuterrarium.terrarium.engine.cli.ktui_support import (
    ktui_unavailable,
    resume_note,
)
from kohakuterrarium.terrarium.engine.cli.terminal_input import (
    reads_terminal,
    replace_input,
)

logger = get_logger(__name__)

if TYPE_CHECKING:
    from kohakuterrarium.cli.approvals import TerminalApprovals
    from kohakuterrarium.session.store import SessionStore
    from kohakuterrarium.terrarium.engine.engine import Terrarium

# Exit codes of ``kt run --task``: the run failed, timed out, was interrupted.
TASK_FAILED = 1
TASK_TIMED_OUT = 124
TASK_INTERRUPTED = 130
# Seconds ``kt run --task`` waits while only background jobs are running, and
# how often it says so.
TASK_BACKGROUND_WAIT = math.inf
TASK_WAIT_NOTICE = 3600.0

_SESSION_DIR = Path.home() / ".kohakuterrarium" / "sessions"
_IMPORT_SESSION_DIR = _SESSION_DIR


def _session_dir() -> Path:
    """Resolve the CLI session root using the shared configuration rules."""
    explicit = os.environ.get("KT_SESSION_DIR")
    if explicit:
        return coerce_fs_path(explicit)
    # Replacement is judged against the import-time value, not a HOME read now.
    if _SESSION_DIR != _IMPORT_SESSION_DIR:
        return _SESSION_DIR
    return config_dir() / "sessions"


def run_agent_cli(
    agent_path: str,
    log_level: str,
    session: str | None = None,
    io_mode: str | None = None,
    llm: str | None = None,
    log_stderr: str = "auto",
    extra_creatures: list[str] | None = None,
    extra_channels: list[str] | None = None,
    task: str | None = None,
    task_timeout: float | None = None,
    task_background_wait: float = TASK_BACKGROUND_WAIT,
    task_foreground: bool = False,
) -> int:
    """Run a creature or recipe from the CLI through the engine.

    ``task`` runs one creature on that input and exits once its background
    jobs have reported back: the reply goes to stdout, everything else to
    stderr, and the exit code is 0, ``TASK_FAILED``, ``TASK_TIMED_OUT`` or
    ``TASK_INTERRUPTED``.

    ``io_mode`` is an *override* — when given, it replaces the focus
    creature's configured input/output modules with a user-facing
    shell:

    - ``"tui"``: Textual full-screen TUI with one tab per creature
      and one ``#channel`` tab per shared channel.
    - ``"cli"``: prompt-toolkit inline rich CLI. Single creature
      focus, output streams to scrollback.
    - ``"plain"``: not yet ported back from the pre-engine path.
    - ``"none"``: explicit "don't override anything" — same as
      omitting ``--mode``.

    When ``io_mode`` is omitted, the creature's configured IO
    modules drive the run. This is the path long-running headless
    background agents (Discord bot, webhook listener, custom polling
    input, etc.) depend on — overriding their IO with a TUI breaks
    them. Don't pass ``--mode`` and the engine just lets them run.
    A recipe nothing wakes by itself lets a person at the terminal
    talk to its root (see ``recipe_terminal``).

    ``task_foreground`` runs every tool and sub-agent call of the task in
    the foreground.
    ``extra_creatures`` and ``extra_channels`` let callers compose an
    ad-hoc team on the command line:

        kt run general --add critic --add planner --channel reviews

    Each ``--add`` spawns a privileged creature into the same
    graph; each ``--channel`` declares a shared channel and wires
    every creature as both listener and sender.
    """
    configure_utf8_stdio(log=True)
    raise_fd_limit(log=True)
    set_level(log_level)
    # Stderr logging would corrupt prompt-toolkit's redraw region —
    # only enable it when the chosen surface leaves the terminal free.
    overlay_owns_terminal = io_mode in ("tui", "cli", "ktui")
    if log_stderr == "on" or (log_stderr == "auto" and not overlay_owns_terminal):
        enable_stderr_logging(log_level)

    if io_mode == "plain":
        print(
            "Warning: --mode plain is not yet ported to the engine path; "
            "falling back to the creature's configured IO."
        )
        io_mode = None
    if io_mode == "ktui" and (reason := ktui_unavailable()):
        print(reason, file=sys.stderr)
        return 1

    try:
        path = resolve_any_path(agent_path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}")
        return 1
    if not path.exists():
        print(f"Error: path not found: {agent_path}")
        return 1
    if task is not None:
        refusal = _task_refusal(task, str(path), io_mode)
        if refusal:
            print(f"Error: {refusal}", file=sys.stderr)
            return 2
    elif task_foreground:
        print("Error: --task-foreground needs --task or --task-file", file=sys.stderr)
        return 2

    try:
        return asyncio.run(
            _run(
                str(path),
                session=session,
                llm=llm,
                io_mode=io_mode,
                extra_creatures=extra_creatures or [],
                extra_channels=extra_channels or [],
                task=task,
                task_timeout=task_timeout,
                task_background_wait=task_background_wait,
                task_foreground=task_foreground,
            )
        )
    except KeyboardInterrupt:
        if task is not None:
            print("Interrupted", file=sys.stderr)
            return TASK_INTERRUPTED
        print("\nInterrupted")
        return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr if task is not None else sys.stdout)
        logger.warning("kt run failed", error=str(exc), exc_info=True)
        return 1


def _task_refusal(task: str, path: str, io_mode: str | None) -> str:
    """Why ``--task`` cannot run with these arguments, or ``""``."""
    if not task.strip():
        return "--task needs a non-empty task"
    if io_mode in ("cli", "tui", "ktui"):
        return f"--task runs without a terminal surface; drop --mode {io_mode}"
    if _looks_like_recipe(path):
        return "--task runs a single creature, not a recipe"
    return ""


async def _run_task(
    agent, task: str, timeout: float | None, background_wait: float
) -> int:
    """Run ``task`` and what its background jobs bring back: reply on stdout.

    ``background_wait`` caps the wait while only background jobs are running;
    ``0`` ends the run with the first turn, ``inf`` sets no limit.
    """
    unlimited = math.isinf(background_wait)
    started = time.monotonic()

    def tell_wait(jobs: list[str]) -> None:
        limit = "" if unlimited else f" for up to {background_wait:g} s"
        hours = int((time.monotonic() - started) // 3600)
        print(
            f"{f'After {hours} h: waiting' if hours else 'Waiting'}{limit} for background work (--task-background-wait): "
            + ", ".join(jobs),
            file=sys.stderr,
        )

    if background_wait == 0:
        result = await agent.run(
            task, timeout=timeout, source="task", raise_on_error=False
        )
    else:
        result = await agent.run_until_settled(
            task,
            timeout=timeout,
            idle_timeout=None if unlimited else background_wait,
            on_wait=tell_wait,
            wait_notice_every=TASK_WAIT_NOTICE,
            source="task",
            raise_on_error=False,
        )
    if result.text:
        print(result.text)
    if result.ok:
        return 0
    print(f"Error: {result.error or result.status}", file=sys.stderr)
    return TASK_TIMED_OUT if result.status == "timeout" else TASK_FAILED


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
) -> int:
    """Resolve a creature/recipe (or run the startup picker) then run it.

    The shared core behind the ``kt-cli`` / ``kt-tui`` front doors and the
    ``kt cli`` / ``kt tui`` subcommand aliases.  ``io_mode`` is forced by
    the caller to ``"cli"`` or ``"tui"``.  When ``agent_path`` is ``None``
    the startup picker runs — which requires an interactive terminal; in a
    non-TTY context we print guidance and return non-zero instead of
    hanging on a picker nobody can drive.
    """
    if agent_path is None:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            print(
                "kt-cli / kt-tui need an interactive terminal to pick an agent.\n"
                "Pass a creature or recipe explicitly "
                "(e.g. `kt-cli @kt-biome/creatures/general`),\n"
                "or run a configured creature headless with `kt run <path>`."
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
    )


async def _run(
    agent_path: str,
    *,
    session: str | None,
    llm: str | None,
    io_mode: str | None,
    extra_creatures: list[str],
    extra_channels: list[str],
    task: str | None = None,
    task_timeout: float | None = None,
    task_background_wait: float = TASK_BACKGROUND_WAIT,
    task_foreground: bool = False,
) -> int:
    from kohakuterrarium.cli.approvals import TerminalApprovals
    from kohakuterrarium.session.store import SessionStore
    from kohakuterrarium.studio.identity.drive_settings import (
        settings as drive_settings,
    )
    from kohakuterrarium.terrarium.config import load_terrarium_config
    from kohakuterrarium.terrarium.engine.engine import Terrarium

    register_group_hooks()
    pwd = str(Path.cwd())
    is_recipe = _looks_like_recipe(agent_path)
    on_screen = io_mode in ("cli", "tui", "ktui")
    approvals = TerminalApprovals(io_mode)
    choose_login_of(llm)

    # Resolve node-local Drive settings once; absent or disabled settings keep
    # the engine Drive-free.
    drive_kwargs = drive_settings.resolve_drive_kwargs()
    surface = io_mode or "configured"
    mark_startup("engine_create_begin", surface=surface)
    async with Terrarium(pwd=pwd, **drive_kwargs) as engine:
        mark_startup("engine_entered", surface=surface)
        store: SessionStore | None = None
        focus_creature_id = ""

        if is_recipe:
            cfg = load_terrarium_config(agent_path)
            # Interactive runs defer missing model credentials so the user can
            # rebind the model from the active surface.
            talk = io_mode is None and person_at_terminal()
            member_ids: list[str] = []
            graph = await engine.apply_recipe(
                cfg,
                pwd=pwd,
                llm=llm,
                strict=False,
                start=not (talk or on_screen),
                created_ids=member_ids,
            )
            focus_creature_id = _pick_focus_creature(engine, graph.graph_id)
            graph_id = graph.graph_id
            if talk:
                members = [engine.get_creature(member) for member in member_ids]
                focus = engine.get_creature(focus_creature_id)
                let_person_talk(members, focus)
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
            if task_foreground:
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
                # otherwise both consumers race for stdin. Configured I/O modes
                # require the creature to start immediately.
                start=not on_screen,
                # A task is the only input and its reply is printed once at the
                # end: the configured input and default output stay unmounted.
                io="headless" if task is not None else "config",
            )
            focus_creature_id = creature.creature_id
            graph_id = creature.graph_id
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
        if is_recipe and (talk or on_screen):
            for member in member_ids:
                await engine.start(member)

        await _apply_cli_topology(
            engine,
            graph_id=graph_id,
            pwd=pwd,
            llm=llm,
            extra_creatures=extra_creatures,
            extra_channels=extra_channels,
            approvals=approvals,
        )

        try:
            if task is not None:
                agent = engine.get_creature(focus_creature_id).agent
                return await _run_task(agent, task, task_timeout, task_background_wait)
            if io_mode == "cli":
                from kohakuterrarium.terrarium.engine.cli.rich import (
                    run_engine_with_rich_cli,
                )

                mark_startup(
                    "surface_run_begin",
                    surface="cli",
                    creature_id=focus_creature_id,
                )
                await run_engine_with_rich_cli(engine, focus_creature_id, store)
            elif io_mode == "ktui":
                from kohakuterrarium.terrarium.engine.cli.ktui import (
                    run_engine_with_ktui,
                )

                mark_startup(
                    "surface_run_begin",
                    surface="ktui",
                    creature_id=focus_creature_id,
                )
                await run_engine_with_ktui(engine, focus_creature_id, store)
            elif io_mode == "tui":
                from kohakuterrarium.terrarium.engine.cli.tui import run_engine_with_tui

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
            if store is not None:
                if session is not None:
                    notes = sys.stderr if task is not None else sys.stdout
                    path = Path(store.path)
                    title = str(store.meta.get("name") or "")
                    note = resume_note(io_mode, path, _session_dir(), title)
                    print(f"\n{note}", file=notes)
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
            )
            if reads_terminal(added.agent.input):
                replace_input(added.agent)
            if approvals is not None:
                await approvals.apply(engine, [added.creature_id])
            await engine.start(added)
        except Exception as exc:
            logger.warning(
                "kt run --add failed", config=cfg_path, error=str(exc), exc_info=True
            )
            print(f"Warning: --add {cfg_path} failed: {exc}")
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
            print(f"Warning: --channel {ch_name} failed: {exc}")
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


def _looks_like_recipe(path: str) -> bool:
    """Return whether a path appears to describe a terrarium recipe."""
    p = Path(path)
    candidates = (
        p / "terrarium.yaml",
        p / "terrarium.yml",
        p / "recipe.yaml",
    )
    if any(c.exists() for c in candidates):
        return True
    if p.is_file() and p.suffix.lower() in (".yaml", ".yml"):
        try:
            text = p.read_text(encoding="utf-8")
        except Exception:
            return False
        return "creatures:" in text and ("channels:" in text or "root:" in text)
    return False


def _pick_focus_creature(engine: "Terrarium", graph_id: str) -> str:
    """Return the creature_id the TUI should focus on.

    Preference order: the privileged root (recipe-declared), the first
    privileged creature, the first creature in the graph.
    """
    graph = engine.get_graph(graph_id)
    privileged: list[str] = []
    fallback: list[str] = []
    for cid in graph.creature_ids:
        try:
            c = engine.get_creature(cid)
        except KeyError:
            continue
        if getattr(c, "is_privileged", False):
            privileged.append(cid)
        else:
            fallback.append(cid)
    if privileged:
        return privileged[0]
    if fallback:
        return fallback[0]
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
        session_root = _session_dir()
        session_root.mkdir(parents=True, exist_ok=True)
        session_file = session_root / f"{graph_id}_{uuid4().hex[:8]}.kohakutr"
    else:
        session_file = Path(session)

    await engine.attach_session(graph_id, session_file)
    store = engine._session_stores[graph_id]
    if config_path and not store.meta.get("config_path"):
        store.meta["config_path"] = config_path
    if config_type in ("agent", "terrarium"):
        store.meta["config_type"] = config_type
    return store


def _resolve_session(query: str | None, last: bool = False) -> Path | None:
    """Resolve a session query to a file path. Used by ``kt resume``.

    Searches the configured session directory for matching files.
    Accepts: full path, filename, name prefix, or None (list/pick).
    """
    if query and Path(query).exists():
        return Path(query)

    if query:
        for ext in (".kohakutr", ".kt"):
            if query.endswith(ext):
                query = query[: -len(ext)]
                break

    session_root = _session_dir()
    if not session_root.exists():
        return None

    sessions = sorted(
        [*session_root.glob("*.kohakutr"), *session_root.glob("*.kt")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    if not sessions:
        return None

    if last:
        return sessions[0]

    if not query:
        print("Recent sessions:")
        shown = sessions[:10]
        for i, s in enumerate(shown, 1):
            meta = _session_preview(s)
            print(f"  {i}. {s.name}  {meta}")
        print()
        try:
            choice = input(f"Pick [1-{len(shown)}] or name prefix: ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(shown):
                return shown[idx]
            return None
        query = choice

    matches = [s for s in sessions if s.stem.startswith(query) or query in s.stem]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        print(f"Multiple matches for '{query}':")
        for i, s in enumerate(matches[:10], 1):
            meta = _session_preview(s)
            print(f"  {i}. {s.name}  {meta}")
        print()
        try:
            choice = input(f"Pick [1-{len(matches[:10])}]: ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(matches[:10]):
                return matches[idx]
        return None

    p = Path(query)
    if p.exists():
        return p
    for ext in (".kohakutr", ".kt"):
        if (session_root / f"{query}{ext}").exists():
            return session_root / f"{query}{ext}"

    return None


def _session_preview(path: Path) -> str:
    """Get a short preview of session metadata."""
    store = None
    try:
        # Read-only: a plain open+close here used to bump last_active,
        # corrupting the recency ordering the resume picker sorts by.
        from kohakuterrarium.session.store import SessionStore

        store = SessionStore.open_readonly(path)
        meta = store.load_meta()
        config_type = meta.get("config_type", "?")
        config_path = meta.get("config_path", "")
        name = Path(config_path).name if config_path else "?"
        return f"({config_type}: {name})"
    except Exception as e:
        logger.warning("Failed to read session label", error=str(e), exc_info=True)
        return ""
    finally:
        if store is not None:
            try:
                store.close()
            except Exception as e:
                logger.warning(
                    "Failed to close session preview store",
                    error=str(e),
                    exc_info=True,
                )
