"""CLI resume command — resume a session via the Terrarium engine.

Uses :meth:`Terrarium.resume` to rebuild creatures from a saved
``.kohakutr`` store, then runs a user-facing surface focused on the
privileged creature in the resumed graph.  ``io_mode`` selects the
surface: none and ``ktui`` open ktui, ``cli`` / ``plain`` the rich inline CLI,
``tui`` the full-screen TUI, which also stands in where ktui is missing. Without
a terminal, no mode and ``plain`` read the lines of standard input instead (see
``piped_input``). A session that another machine has goes on there, and one that a KT of
this computer runs already is shown from there, or does the work of a script there
(``resume_there``).
"""

import asyncio
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from kohakuterrarium.cli.asking import asked, tell
from kohakuterrarium.cli.kept_aside import tell_unsaved
from kohakuterrarium.cli.leaving import Leaving
from kohakuterrarium.cli.resume.missing_pictures import NotRepaired, ask_about
from kohakuterrarium.cli.resume.left_out import ask_about_parts
from kohakuterrarium.cli.notes import (
    packages_watched,
    tell_config_notes,
    tell_guards,
)
from kohakuterrarium.cli.run.piped_input import PipedRun, stdin_is_piped
from kohakuterrarium.cli.resume.progress import progress_line
from kohakuterrarium.cli.session_file import (
    given_title,
    none_fits,
    resolve_session,
    row_of,
    session_dir,
    shown_title,
)
from kohakuterrarium.cli.stopped import STOPPED, StoppedRun
from kohakuterrarium.cli.task.given import Task
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.studio.hooks import register_group_hooks
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.file.scope import share_of
from kohakuterrarium.utils.logging import (
    configure_utf8_stdio,
    enable_stderr_logging,
    get_logger,
    set_level,
)
from kohakuterrarium.utils.platform.math_threads import import_numpy
from kohakuterrarium.utils.process.limits import lift_process_limits
from kohakuterrarium.utils.process.startup_trace import mark as mark_startup
from kohakuterrarium.terminal.launch.ktui_support import (
    ktui_unavailable,
    resume_note,
    take_next_session,
)

logger = get_logger(__name__)

if TYPE_CHECKING:
    from kohakuterrarium.session.resume.images import MissingImagesPolicy
    from kohakuterrarium.terrarium.engine.engine import Terrarium

watched = deferred("kohakuterrarium.hosting.loop_watchdog:watched")
run_state = deferred_module("kohakuterrarium.session.run_state")
_engine = deferred_module("kohakuterrarium.terrarium.engine.engine")
_images = deferred_module("kohakuterrarium.session.resume.images")
read_session_meta = deferred(
    "kohakuterrarium.session.readonly.metadata:read_session_meta"
)
guards_on_screen = deferred("kohakuterrarium.cli.run.approvals:guards_on_screen")
resolve_drive_kwargs = deferred(
    "kohakuterrarium.studio.identity.drive_settings.settings:resolve_drive_kwargs"
)
join_running = deferred("kohakuterrarium.cli.resume.there:join_running")
resume_there = deferred("kohakuterrarium.cli.resume.there:resume_there")
go_on_in_server = deferred("kohakuterrarium.cli.resume.there:go_on_in_server")
gem_of = deferred("kohakuterrarium.studio.gems.saved:gem_of")
TaskRun = deferred("kohakuterrarium.cli.task.work:TaskRun")
wait_only_if_set = deferred("kohakuterrarium.core.recovery.outage:wait_only_if_set")
_run_classes = deferred_module("kohakuterrarium.studio.sessions.live.run_classes")
reading_first = deferred("kohakuterrarium.session.migrations.converting:reading_first")
check_picked_model = deferred("kohakuterrarium.llm.profiles.resolve:check_picked_model")
seat_who_asks = deferred("kohakuterrarium.terrarium.guest.seat:seat_who_asks")
damaged_error = deferred("kohakuterrarium.session.repair.damage:damaged_error")
is_empty_file = deferred("kohakuterrarium.session.repair.damage:is_empty_file")
resolve_resume_path = deferred(
    "kohakuterrarium.session.readonly.target:resolve_resume_path"
)


async def run_engine_with_rich_cli(engine, focus, store):
    from kohakuterrarium.terminal.launch.rich import (
        run_engine_with_rich_cli as run,
    )

    await run(engine, focus, store)


async def run_engine_with_tui(engine, focus, store):
    from kohakuterrarium.terminal.launch.tui import run_engine_with_tui as run

    await run(engine, focus, store)


async def run_engine_with_ktui(engine, focus, store):
    from kohakuterrarium.terminal.launch.ktui import run_engine_with_ktui as run

    await run(engine, focus, store)


def _reads_lines(io_mode: str | None) -> bool:
    return io_mode in (None, "plain") and stdin_is_piped()


def resume_cli(
    query: str | None,
    pwd_override: str | None,
    log_level: str,
    last: bool = False,
    io_mode: str | None = None,
    llm: str | None = None,
    log_stderr: str = "auto",
    missing_images: "MissingImagesPolicy | None" = None,
    here: bool = False,
    task: Task | None = None,
    all_parts: bool = False,
) -> int:
    """Resume an agent or terrarium session via the engine.

    One that a worker has is resumed on that machine by the running KT, and that of a
    Gems by the KT server; ``here`` goes on with the file on this computer.

    ``all_parts`` uses what only the file of a session from elsewhere names; without it
    a person at the terminal is asked once.

    ``io_mode`` selects the resumed surface (see the module); no mode opens
    ktui. ``log_stderr="auto"`` skips stderr mirroring because every surface
    owns the terminal. ``task`` is given to the creature that would be talked to, in
    place of a surface, as ``run_agent_cli`` does it.
    """
    configure_utf8_stdio(log=True)
    lift_process_limits(log=True)
    set_level(log_level)

    if log_stderr == "on":
        enable_stderr_logging(log_level)
    if task is not None and io_mode not in (None, "plain"):
        text = f"--task runs without a terminal surface; drop --mode {io_mode}"
        print(say("Error: {error}", error=reason(text)), file=sys.stderr)
        return 2
    by_script = task is not None or _reads_lines(io_mode)
    if io_mode == "ktui" and (missing := ktui_unavailable()):
        print(missing, file=sys.stderr)
        return 1

    path = resolve_session(query, last=last, elsewhere=True)
    if path is None:
        if query:
            none = "No session matches '{query}'. All of them: {command}"
            left = "No session chosen for: {query}"
            text = none if none_fits(query) else left
            print(say(text, query=query, command="kt resume"), file=sys.stderr)
        else:
            empty = "No session chosen. The saved ones are in {folder}"
            print(say(empty, folder=session_dir()), file=sys.stderr)
        return 1

    import_numpy()
    stopped = StoppedRun(by_script=by_script)
    row = None if here else row_of(path)
    if row is not None and row.machines:
        code = _in_server(
            stopped,
            lambda: resume_there(
                row,
                pwd=pwd_override,
                llm=llm,
                io_mode=io_mode,
                missing_images=missing_images,
                by_script=by_script,
                task=task,
                all_parts=all_parts,
            ),
        )
        if code is not None:
            return code
        path = row.here
    if not (here or by_script or ktui_unavailable()):
        if gem := gem_of(path):
            home = "{name} is a Gems: it lives in the KT server, and so its conversation opens there."
            print(say(home, name=gem), file=sys.stderr)
            return go_on_in_server(str(path), llm)

    try:
        path = resolve_resume_path(path)
        if is_empty_file(path):
            raise damaged_error(path)
    except Exception as exc:
        print(say("Error: {error}", error=reason(exc)), file=sys.stderr)
        return 1
    if pwd_override is None:
        code = _in_server(
            stopped,
            lambda: join_running(
                path,
                llm=llm,
                io_mode=io_mode,
                by_script=by_script,
                task=task,
                all_parts=all_parts,
            ),
        )
        if code is not None:
            return code
    if io_mode is None and not by_script:
        io_mode = "ktui"
        if missing := ktui_unavailable():
            print(missing, file=sys.stderr)
            io_mode = "tui"
    mark_startup("session_found", surface=io_mode or "lines")
    resolved_pwd = _resolve_missing_pwd(path, pwd_override)
    if resolved_pwd is False:
        if not is_terminal(sys.stdin):
            return 1
        tell(say("Resume cancelled."))
        return int(by_script)

    since = time.time()
    try:
        check_picked_model(llm)
        with stopped.watched(signals=by_script):
            if not all_parts:
                all_parts = ask_about_parts(
                    path,
                    resolved_pwd,
                    asks=not by_script,
                    guard_defaults=guards_on_screen(None if by_script else io_mode),
                )
            run = _run(
                path, resolved_pwd, llm, io_mode, missing_images, task, all_parts
            )
            result = asyncio.run(watched(stopped.ends_with(run)))
    except STOPPED:
        result = stopped.told()
        if not by_script:
            return result
    except NotRepaired as exc:
        return exc.code or int(by_script)
    except Exception as exc:
        print(say("Error: {error}", error=reason(exc)), file=sys.stderr)
        return 1
    notes = sys.stderr if by_script else sys.stdout
    if not tell_unsaved(since, notes) and (result == 0 or task) and path.exists():
        title, shown = given_title(path), shown_title(path)
        note = resume_note(path, session_dir(), title, shown)
        print(f"\n{note}", file=notes)
    # ktui's /resume picked another session: resume it now, in the same surface
    following = take_next_session()
    if following:
        return resume_cli(
            following,
            None,
            log_level,
            io_mode=io_mode,
            llm=llm,
            log_stderr=log_stderr,
            missing_images=missing_images,
        )
    return result


def _in_server(stopped: StoppedRun, work: Callable[[], int | None]) -> int | None:
    """``work``, which a running KT does; a script that is stopped takes it back."""
    if not stopped.by_script:
        return work()
    try:
        with stopped.watched():
            return work()
    except STOPPED:
        return stopped.told()


def _resolve_missing_pwd(path, pwd_override: str | None) -> str | None | Literal[False]:
    """Resolve a usable working directory for a resumed session."""
    if pwd_override:
        return pwd_override
    try:
        saved = (read_session_meta(path) or {}).get("pwd", "")
    except Exception:
        return pwd_override
    if not saved or share_of(saved) or os.path.isdir(saved):
        return pwd_override
    if not is_terminal(sys.stdin):
        gone = (
            "The folder of this session is not on this computer: {path}."
            " Name another one with --pwd."
        )
        print(say(gone, path=saved), file=sys.stderr)
        return False
    tell(say("The folder of this session is not on this computer: {path}", path=saved))
    while True:
        entered = asked(say("Go on in which folder? (Enter leaves) "))
        if not entered:
            return False
        if os.path.isdir(entered):
            return entered
        tell(say("This is not a folder: {path}", path=entered))


def _last_run_of(path) -> dict[str, Any]:
    """What the creatures were at when the session last ran (requires blocking)."""
    with reading_first(path):
        last_run = _run_classes.read_last_run(path)
    # Whoever opens a session in a terminal wants its creatures to work.
    last_run["classes"] = {
        name: found
        for name, found in last_run["classes"].items()
        if found != run_state.STOPPED
    }
    return last_run


async def _run(
    path,
    pwd_override,
    llm,
    io_mode: str | None,
    missing_images: "MissingImagesPolicy | None" = None,
    task: Task | None = None,
    all_parts: bool = False,
) -> int:
    """Resume the engine and run the task or the selected interactive surface."""
    surface = io_mode or "lines"
    mark_startup("engine_create_begin", surface=surface)
    register_group_hooks()
    if task is not None or _reads_lines(io_mode):
        wait_only_if_set()
    last_run, confirmation = None, None
    while True:
        try:
            with progress_line(path):
                if last_run is None:
                    last_run = await asyncio.to_thread(_last_run_of, path)
                engine = await _engine.Terrarium.resume(
                    str(path),
                    pwd=pwd_override,
                    llm=llm,
                    missing_images=missing_images or "error",
                    image_repair_confirmation=confirmation,
                    use_all_parts=all_parts,
                    guard_defaults=guards_on_screen(None if task else io_mode),
                    **resolve_drive_kwargs(),
                )
            break
        except _images.MissingResumeImagesError as exc:
            confirmation = ask_about(exc.detail, missing_images)
    lines = _reads_lines(io_mode)
    shown = io_mode != "ktui" and not lines and task is None
    async with Leaving() as leaving, packages_watched(shown), engine:
        mark_startup("engine_entered", surface=surface)
        graph_id = next(iter(engine._topology.graphs.keys()), None)
        if graph_id is None:
            print(say("This session is empty."), file=sys.stderr)
            return 1
        store = engine._session_stores[graph_id]
        focus = _pick_focus(engine, graph_id)
        for creature in engine.list_creatures():
            creature.resume()
        await _run_classes.apply_run_classes(
            engine, graph_id, **last_run, nudge=False, send_inputs=False
        )
        # Resume rebuilds the focus creature with NoneInput and starts
        # it, so neither launcher's stdin-swap fires; both drive input
        # via ``inject_input``. ``plain`` has no distinct engine surface
        # — alias it to the rich inline CLI.
        if io_mode != "ktui":
            tell_config_notes(engine.list_creatures())
            tell_guards(engine.list_creatures())
        if task is not None:
            members = engine.list_creatures()
            for member in members:
                await member.wait_restoration_ready()
            replaced = engine.get_creature(focus).agent.output_router.default_output
            task_run = TaskRun(engine, engine.get_creature(focus), task)
            await replaced.stop()
            for member in members:
                task_run.take_in(member)
            return await task_run.done(Path(store.path))
        if lines:
            piped_run = PipedRun(engine, engine.get_creature(focus))
            await piped_run.hand_over()
            return await piped_run.wait()
        await seat_who_asks(engine, graph_id)
        if io_mode == "ktui":
            await run_engine_with_ktui(engine, focus, store)
        elif io_mode in ("cli", "plain"):
            await run_engine_with_rich_cli(engine, focus, store)
        else:
            await run_engine_with_tui(engine, focus, store)
        leaving.begin()
        return 0


def _pick_focus(engine: "Terrarium", graph_id: str) -> str:
    """Select the privileged creature, or the first available fallback."""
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
    raise RuntimeError(f"resumed graph {graph_id!r} has no creatures")
