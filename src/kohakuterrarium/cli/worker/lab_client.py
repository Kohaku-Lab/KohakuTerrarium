"""Foreground worker process — connects to a lab-host as a client.

``kt lab-client --host wss://host.lan:8100 --token T --name worker-1``
runs until Ctrl+C, exposing the local :class:`Terrarium` engine to the
host via four APP adapters (runtime, events, files, deploy).

This command does not start a web UI. The controller's Studio reaches
worker services through Lab.
"""

import argparse
import asyncio
import json
import os
import platform
import signal
import sys
import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from typing import Any

from kohakuterrarium import __version__
from kohakuterrarium.cli.serve.config_layers import load_layered_config
from kohakuterrarium.cli.worker.login_service import TO_JOIN, login_note
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.worker.address import address_meant
from kohakuterrarium.cli.worker.standing import NEW_ADDRESS, NO_MORE
from kohakuterrarium.laboratory import ClientConfig
from kohakuterrarium.laboratory._internal.client import ClientConnector, LinkChange
from kohakuterrarium.laboratory._internal.protocol import LAB_PROTOCOL_VERSION
from kohakuterrarium.laboratory._internal.transport.base import Transport
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.laboratory.pairing.address import is_brought
from kohakuterrarium.laboratory.pairing.joined import JoinedFile
from kohakuterrarium.machines.answers import (
    StudioCatalogAdapter,
    StudioIdentityAdapter,
    TerrariumSessionAdapter,
)
from kohakuterrarium.machines.answers._worker_session import (
    WorkerSessionAttacher,
)
from kohakuterrarium.machines.identity_cache import IdentityCache
from kohakuterrarium.laboratory.machine_id import machine_id
from kohakuterrarium.machines.node.parts import NodeParts
from kohakuterrarium.llm.profiles.api_keys import (
    clear_api_key_resolver,
    register_api_key_resolver,
)
from kohakuterrarium.llm.keys.states import follow as follow_keys
from kohakuterrarium.llm.keys.states import unfollow as unfollow_keys
from kohakuterrarium.llm.presets.store import set_remote_default
from kohakuterrarium.llm.pictures import choice as pictures
from kohakuterrarium.llm.profiles.compaction import idle as compact_idle
from kohakuterrarium.llm.profiles.compaction.model import follow_host
from kohakuterrarium.llm.codex.auth import (
    clear_codex_lender,
    clear_codex_resolver,
    register_codex_lender,
    register_codex_resolver,
)
from kohakuterrarium.packages.installed.newer import keep_looking
from kohakuterrarium.hosting.at_login.here import (
    RunningHere,
    ends_when_asked,
    set_worker,
)
from kohakuterrarium.hosting.at_login.parted import Parted
from kohakuterrarium.hosting.ending import end_process_soon
from kohakuterrarium.hosting.loop_watchdog import LoopWatchdog
from kohakuterrarium.hosting.interpreter import tune_server_interpreter
from kohakuterrarium.hosting.process_metrics import get_aggregator
from kohakuterrarium.studio.hooks import register_group_hooks
from kohakuterrarium.studio.identity import session_summary
from kohakuterrarium.studio.identity.drive_settings import settings as _drive_settings
from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.node.project_servers import follow_projects
from kohakuterrarium.studio.sessions.summary.tracking import track as track_summaries
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.utils.config_dir import config_path, speaks_from
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import (
    configure_utf8_stdio,
    enable_stderr_logging,
    get_logger,
    set_level,
)
from kohakuterrarium.utils.process.limits import lift_process_limits
from kohakuterrarium.utils.timing.clock import awake
from kohakuterrarium.utils.wording.template import values_of

make_meeting = deferred(
    "kohakuterrarium.laboratory._internal.transport.meeting:MeetingTransport"
)
what_works = deferred("kohakuterrarium.studio.node.staying:what_works")

logger = get_logger(__name__)

# How often a worker whose host comes to it looks whether it is still wanted.
_LOOK_SECONDS = 30.0


def _pairing_of(args: argparse.Namespace) -> JoinedFile | None:
    """The pairing in the worker's folder, unless a host or a token is given."""
    file = JoinedFile(config_path())
    return None if args.host or args.token or file.read() is None else file


def _lacks_settings(args: argparse.Namespace) -> bool:
    """Whether a setting that a worker needs is missing; says which."""
    missing = [
        flag
        for flag, value in (
            (("host", "KT_HOST_URL"), args.host),
            (("token", "KT_HOST_TOKEN"), args.token),
            (("name", "KT_CLIENT_NAME"), args.name),
        )
        if not value
    ]
    if missing:
        names = ", ".join(
            say("--{name} (or {variable})", name=name, variable=variable)
            for name, variable in missing
        )
        print(say("This worker lacks: {names}", names=names), file=sys.stderr)
    return bool(missing)


def _settings_to_keep(args: argparse.Namespace) -> dict[str, Any]:
    """The ``client.yaml`` that starts this worker with no other setting."""
    return {
        "host_url": args.host,
        "host_token": args.token,
        "client_name": args.name,
        "session_dir": os.path.abspath(args.session_dir) if args.session_dir else "",
        "heartbeat_interval": args.heartbeat_interval,
        "log_level": args.log_level,
    }


def lab_client_cli(args: argparse.Namespace) -> int:
    """Resolve worker configuration and run the foreground Lab client."""
    if getattr(args, "about", False):
        said = {"version": __version__, "laboratory": LAB_PROTOCOL_VERSION}
        print(json.dumps(said))
        return 0
    environment = dict(os.environ)
    # The folder is known first: its ``client.yaml`` is one of the layers.
    if args.home_dir:
        os.environ["KT_CONFIG_DIR"] = args.home_dir
    cfg = load_layered_config("client")
    # Explicit CLI values take precedence over environment, YAML, and defaults.
    if not args.host:
        args.host = cfg.get("host_url") or ""
    if not args.token:
        args.token = cfg.get("host_token") or ""
    if not args.name:
        args.name = cfg.get("client_name") or platform.node().strip()
    if not args.home_dir:
        args.home_dir = cfg.get("home_dir") or ""
    if not args.session_dir:
        args.session_dir = cfg.get("session_dir") or ""
    if args.heartbeat_interval == 5.0 and cfg.get("heartbeat_interval"):
        args.heartbeat_interval = float(cfg["heartbeat_interval"])
    args.log_level = args.log_level or cfg.get("log_level") or ""
    args.ends_without_host = float(cfg["ends_without_host_hours"]) * 3600

    # Set the config home before any configuration consumer first resolves it.
    if args.home_dir:
        os.environ["KT_CONFIG_DIR"] = args.home_dir

    args.joined = _pairing_of(args)
    if args.joined is None and _lacks_settings(args):
        return 2
    set_worker(RunningHere(config_path(), _settings_to_keep(args), environment))
    # A person at a terminal gets the lines of :func:`_tell`.
    args.log_level = args.log_level or ("WARNING" if sys.stderr.isatty() else "INFO")

    # The logger may initialize before this command sets the environment, so
    # install stderr logging explicitly rather than relying on KT_LOG_STDERR.
    os.environ.setdefault("KT_LOG_STDERR", "1")
    configure_utf8_stdio(log=True)
    lift_process_limits(log=True)
    tune_server_interpreter()
    set_level(args.log_level)
    enable_stderr_logging(args.log_level)
    undo = speaks_from("worker")
    try:
        asyncio.run(_run_process(args))
        return 0
    except KeyboardInterrupt:
        print(f"\n{say('The worker is stopped.')}")
        return 0
    except Exception as e:
        stopped = say("The worker stopped: {reason}", reason=reason(e))
        print(stopped, file=sys.stderr)
        return 1
    finally:
        undo()


@dataclass(frozen=True)
class RunningWorker:
    """The parts of a worker that is connected to its host."""

    client: ClientConnector
    engine: Terrarium
    identity_cache: IdentityCache


@asynccontextmanager
async def running_worker(
    config: ClientConfig,
    *,
    session_dir: str | None = None,
    drive_kwargs: dict[str, Any] | None = None,
    on_change: Callable[[LinkChange, str], None] = lambda _change, _reason: None,
    wants_back: Callable[[], bool] = lambda: False,
    on_made: Callable[[ClientConnector], None] = lambda _client: None,
    joined: JoinedFile | None = None,
    transport: Transport | None = None,
) -> AsyncIterator[RunningWorker]:
    """A worker of the host that ``config`` names, connected while the block runs.

    ``drive_kwargs`` are the engine's Drive settings, else those of this machine.
    ``wants_back`` says whether the user here wants to join again after the worker was
    disconnected there; ``on_made`` gets its connector before it connects. With
    ``joined`` it comes by its pairing, and address and token of ``config`` do not count.
    ``transport`` is another way to the host than a WebSocket.
    """
    client = ClientConnector(
        config,
        transport or WebSocketTransport(),
        framework_version=__version__,
        on_change=on_change,
        wants_back=wants_back,
        joined=joined,
    )
    on_made(client)
    # Drive settings are node-local; invalid or disabled settings resolve to a
    # Drive-disabled engine rather than preventing worker startup.
    register_group_hooks()
    if drive_kwargs is None:
        drive_kwargs = _drive_settings.resolve_drive_kwargs()
    engine = follow_projects(Terrarium(served=True, **drive_kwargs))
    engine._runtime_prompt.attach()
    # The runtime adapter needs the attacher at construction time so newly
    # spawned creatures persist locally and mirror events to the controller.
    session_attacher = WorkerSessionAttacher(
        engine,
        client,
        session_dir=session_dir,
        worker_name=config.client_name,
    )
    # Pre-warmed synchronous resolvers let LLM construction use controller-held
    # credentials without performing network I/O from the synchronous lookup.
    identity_cache = IdentityCache(client)
    register_api_key_resolver(identity_cache.sync_api_key, identity_cache.sync_key_list)
    follow_keys(identity_cache.tell_host)
    # Codex uses the same cache path to avoid falling back to the worker-local,
    # intentionally isolated OAuth store.
    register_codex_resolver(identity_cache.sync_codex_tokens)
    register_codex_lender(identity_cache.renew_codex_tokens)
    # What its creatures use counts from the first turn on; the host asks for it.
    get_aggregator()
    # Preserve the host-local attach event shape across the Lab boundary.
    operations.load()
    parts = NodeParts(
        engine,
        client,
        session_attacher=session_attacher,
        identity_cache=identity_cache,
    )
    TerrariumSessionAdapter(
        engine,
        client,
        session_attacher=session_attacher,
        prepare_model=parts.runtime.prepare_model,
        prepare_shared_models=parts.runtime.prepare_shared_models,
    )
    follow_host(parts.runtime.host_compact_model)
    compact_idle.follow_host(parts.runtime.host_compact_when_idle)
    pictures.follow_host(parts.runtime.host_pictures)
    session_summary.follow_host(parts.runtime.host_summary_settings)
    track_summaries(engine)
    StudioCatalogAdapter(client)
    # Identity remains node-local because OAuth tokens and provider credentials
    # may be process- or machine-specific.
    StudioIdentityAdapter(client)

    try:
        await client.start()
        session_attacher.catch_up()
        # What creatures here sent to a machine that is away outlives this process.
        parts.keep_on(session_attacher.shelf)
        yield RunningWorker(client, engine, identity_cache)
    finally:
        # Session tees finish before the client, which sends their last events.
        try:
            await session_attacher.finish()
        except Exception:  # pragma: no cover - defensive
            pass
        # Resolver registration is process-global and must not leak into later runs.
        try:
            unfollow_keys(identity_cache.tell_host)
            clear_api_key_resolver()
        except Exception:  # pragma: no cover - defensive
            pass
        try:
            clear_codex_resolver()
            clear_codex_lender()
        except Exception:  # pragma: no cover - defensive
            pass
        follow_host(None)
        pictures.follow_host(None)
        session_summary.follow_host(None)
        set_remote_default("")
        await parts.end_streams()
        await client.stop()
        parts.close()
        session_attacher.shelf.close()
        await engine.shutdown()


_OTHER_ADDRESS = "If the computer of the host has another address now, copy the command there again under Settings > Machines, and run it here."


def _said(why: str) -> str:
    """Why there is no connection, in the language of the user."""
    lost = "could not connect to {address}: {why}"
    if (told := values_of(lost, why)) is None:
        return reason(why)
    return say(lost, address=told["address"], why=reason(told["why"]))


class _JoinsAgain:
    """The way back for a worker that was disconnected at its host: enter in its terminal,
    or ``kt service join`` from anywhere on this computer."""

    def __init__(self, name: str) -> None:
        self.parted = Parted(config_path())
        # The empty input of Windows says that it is a terminal too.
        self.has_terminal = all(
            one is not None and one.isatty() for one in (sys.stdin, sys.stderr)
        )
        self._name = name
        self._client: ClientConnector | None = None
        self._listens = False

    def belongs_to(self, client: ClientConnector) -> None:
        self._client = client

    def changed(self, change: LinkChange, host: str) -> None:
        """Keep over restarts whether the worker is to stay off."""
        try:
            if change is LinkChange.CONNECTED:
                self.parted.forget()
            elif change is LinkChange.PARTED:
                self.parted.note(self._name, host)
        except OSError as exc:
            logger.warning("the folder of the worker is not written", error=str(exc))
        if change is LinkChange.PARTED and self.has_terminal and not self._listens:
            self._listens = True
            loop = asyncio.get_running_loop()
            reads = threading.Thread(target=self._read, args=(loop,), daemon=True)
            reads.start()

    def how(self) -> str:
        """What the user of this computer does to join again."""
        if self.has_terminal:
            return say("Enter joins again; Ctrl+C stops.")
        return say(TO_JOIN, command=f"kt service join --name {self._name}")

    def _read(self, loop: asyncio.AbstractEventLoop) -> None:
        for _line in sys.stdin:
            if self.parted.ask_back() and self._client is not None:
                loop.call_soon_threadsafe(self._client.try_now)


def _tell(
    host: str,
    change: LinkChange,
    why: str,
    *,
    first: bool,
    back: str = "",
    paired: bool = False,
    has_left: bool = False,
) -> None:
    """Say at the terminal what happened to the connection to ``host``."""
    match change:
        case LinkChange.LOST:
            lost = "The connection to {host} is lost. What runs here goes on."
            text = say(lost, host=host)
        case LinkChange.NOT_YET:
            said = _said(why)
            said = f"{said[:1].upper()}{said[1:]}".rstrip(".。 ")
            again = "{reason}. KT tries again until it works; Ctrl+C stops."
            text = say(again, reason=said)
            if paired:
                new = say(NEW_ADDRESS, host=host, command="kt join <address>")
                text = f"{text}\n{new}"
            elif why.startswith("could not connect"):
                text = f"{text}\n{say(_OTHER_ADDRESS)}"
        case LinkChange.PARTED:
            parts = [say("Disconnected at {host} by its user.", host=why)]
            if not first:
                parts.append(say("What runs here goes on."))
            text = " ".join((*parts, back)).replace("。 ", "。")
        case LinkChange.REMOVED if has_left:
            text = say(NO_MORE, host=why)
        case LinkChange.REMOVED:
            gone = "The user of {host} removed this computer. To join again it needs a new code: {command}"
            text = say(gone, host=why, command="kt join <address> <code>")
        case LinkChange.CONNECTED if not first:
            text = say("Connected to {host} again.", host=host)
        case _:
            return
    print(text, file=sys.stderr, flush=True)


def _host_name(args: argparse.Namespace) -> str:
    """What to call the host in a sentence: its name if it was paired, else its address."""
    file: JoinedFile | None = getattr(args, "joined", None)
    joined = file.read() if file is not None else None
    return joined.host if joined is not None else args.host


class _Stay:
    """How long a worker stays whose host comes to it by itself: for ``seconds`` after the
    last line of the host and the last work here, or until somebody asks for the end."""

    def __init__(self, seconds: float) -> None:
        self.meeting = make_meeting(config_path())
        self._seconds = seconds
        self._quiet_since = awake()
        # The engine of the worker, once it runs.
        self.engine: Terrarium | None = None

    async def until_over(self) -> None:
        over, looks = self.meeting.over, min(_LOOK_SECONDS, self._seconds / 4)
        while not over.is_set():
            with suppress(asyncio.TimeoutError):
                await asyncio.wait_for(over.wait(), looks)
            # A line may come while it is looked for work.
            if self.meeting.is_met or await self._works() or self.meeting.is_met:
                self._quiet_since = awake()
            elif awake() - self._quiet_since >= self._seconds:
                # Whoever came in from here on would be cut off.
                self.meeting.shut()
                return

    async def _works(self) -> bool:
        if self.engine is None:
            return False
        try:
            return bool(await what_works(self.engine))
        except Exception:
            logger.exception("it is not known what works here, so the worker stays")
            return True


async def _wait_and_work(
    args: argparse.Namespace, config: ClientConfig, joined: asyncio.Event
) -> None:
    """Serve a host that comes to this computer by itself, for as long as it does."""
    stay = _Stay(args.ends_without_host)
    work = asyncio.create_task(_work(args, config, joined, stay))
    over = asyncio.create_task(stay.until_over())
    try:
        await asyncio.wait({work, over}, return_when=asyncio.FIRST_COMPLETED)
        if over.done():
            why = "it is asked to" if stay.meeting.over.is_set() else "nobody needs it"
            logger.info("the worker ends", why=why)
    finally:
        ending = asyncio.create_task(_end_whole((work, over), stay.meeting))
        while not ending.done():
            # Whoever asks for the end once more does not cut it short.
            with suppress(asyncio.CancelledError):
                await asyncio.wait({ending})
        ending.result()
    if not work.cancelled():
        work.result()


async def _end_whole(tasks: tuple[asyncio.Task[None], ...], meeting: Any) -> None:
    """End what the worker does, with its sessions saved, and then its place to meet."""
    await meeting.tell_end()
    for one in tasks:
        one.cancel()
    await asyncio.wait(tasks)
    await meeting.close()


async def _work(
    args: argparse.Namespace,
    config: ClientConfig,
    joined: asyncio.Event,
    stay: _Stay | None = None,
) -> None:
    """Connect to the host and serve it until this is cancelled; with ``stay`` the host
    comes here."""
    again = _JoinsAgain(args.name)
    pairing: JoinedFile | None = getattr(args, "joined", None)

    def on_change(change: LinkChange, reason: str) -> None:
        again.changed(change, reason)
        if pairing is not None:
            pairing.tell(change.value, reason)
        first, paired = not joined.is_set(), pairing is not None
        host = _host_name(args)
        _tell(
            host,
            change,
            reason,
            first=first,
            back=again.how(),
            paired=paired,
            has_left=paired and pairing.read() is None,
        )
        if change is LinkChange.CONNECTED:
            joined.set()
        elif change is LinkChange.REMOVED and stay is not None:
            stay.meeting.over.set()

    session_dir = args.session_dir or None
    async with running_worker(
        config,
        session_dir=session_dir,
        on_change=on_change,
        wants_back=again.parted.wants_back,
        on_made=again.belongs_to,
        joined=pairing,
        transport=stay.meeting if stay is not None else None,
    ) as worker:
        if stay is not None:
            stay.engine = worker.engine
        # ``name`` is reserved by LogRecord, so the context uses client_name.
        host = _host_name(args)
        logger.info("lab-client connected", client_name=args.name, host=host)
        there = "Worker '{name}' is connected to {host}."
        print(say(there, name=args.name, host=host), flush=True)
        if sys.stdout.isatty() and (note := login_note(args.name, bool(args.home_dir))):
            print(note)
        # For as long as it serves: what is newer than the packages of this machine.
        await keep_looking()


async def _run_process(args: argparse.Namespace) -> None:
    """The worker and the end of its process."""
    try:
        await _run_worker(args)
    finally:
        end_process_soon()


async def _run_worker(args: argparse.Namespace) -> None:
    """Worker process body — run the worker until a signal stops it."""
    logger.info(
        "lab-client boot",
        client_name=args.name,
        host_url=args.host,
        token_present=bool(args.token),
        heartbeat_interval=args.heartbeat_interval,
        session_dir=args.session_dir or "(default)",
    )
    config = ClientConfig(
        client_name=args.name,
        host_url=args.host,
        token=args.token,
        heartbeat_interval_seconds=args.heartbeat_interval,
        machine=await asyncio.to_thread(machine_id),
    )
    stop_event = asyncio.Event()
    loop = asyncio.get_event_loop()

    if sys.platform == "win32":
        # Windows lacks ``loop.add_signal_handler``; bridge the synchronous
        # handler into the event loop so asynchronous cleanup can still run.
        def _on_sigint_win(_signum, _frame):
            """Schedule worker shutdown from the Windows signal handler."""
            loop.call_soon_threadsafe(stop_event.set)

        on_sigint_before = signal.signal(signal.SIGINT, _on_sigint_win)
        ends_when_asked(lambda: loop.call_soon_threadsafe(stop_event.set))
    else:

        def _on_signal_posix():
            """Request worker shutdown from a POSIX signal handler."""
            stop_event.set()

        loop.add_signal_handler(signal.SIGTERM, _on_signal_posix)
        loop.add_signal_handler(signal.SIGINT, _on_signal_posix)

    if args.host and (meant := address_meant(args.host)):
        print(
            say(
                "Nothing listens at {address}. If this is the computer of the host, use "
                "--host {meant}",
                address=args.host,
                meant=meant,
            ),
            file=sys.stderr,
        )
    watchdog = LoopWatchdog()
    watchdog.start()
    joined = asyncio.Event()
    pairing = getattr(args, "joined", None)
    known = await asyncio.to_thread(pairing.read) if pairing is not None else None
    comes_here = known is not None and is_brought(known.address)
    work = asyncio.create_task(
        (_wait_and_work if comes_here else _work)(args, config, joined)
    )
    stop = asyncio.create_task(stop_event.wait())
    try:
        await asyncio.wait({work, stop}, return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:
        # Ctrl+C on some platforms; a worker that has joined leaves in order below.
        if not joined.is_set():
            raise
    finally:
        stop.cancel()
        work.cancel()
        await asyncio.wait({work})
        watchdog.stop()
        if sys.platform == "win32":
            # The loop closes soon, and could take no further Ctrl+C.
            signal.signal(signal.SIGINT, on_sigint_before)
    if not work.cancelled():
        work.result()


__all__ = ["RunningWorker", "lab_client_cli", "running_worker"]
