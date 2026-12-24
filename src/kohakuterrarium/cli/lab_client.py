"""Foreground worker process — connects to a lab-host as a client.

``kt lab-client --host wss://host.lan:8100 --token T --name worker-1``
runs until Ctrl+C, exposing the local :class:`Terrarium` engine to the
host via four APP adapters (runtime, events, files, deploy).

This command does not start a web UI. The controller's Studio reaches
worker services through Lab.
"""

import argparse
import asyncio
import os
import platform
import signal
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from kohakuterrarium import __version__
from kohakuterrarium.cli._config_layers import load_layered_config
from kohakuterrarium.cli.login_service import login_note
from kohakuterrarium.cli.worker_address import address_meant
from kohakuterrarium.laboratory import ClientConfig
from kohakuterrarium.laboratory._internal.client import ClientConnector
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.laboratory.adapters import (
    StudioCatalogAdapter,
    StudioIdentityAdapter,
    TerrariumSessionAdapter,
)
from kohakuterrarium.laboratory.adapters._worker_session import (
    WorkerSessionAttacher,
)
from kohakuterrarium.laboratory.identity_cache import IdentityCache
from kohakuterrarium.laboratory.machine_id import machine_id
from kohakuterrarium.laboratory.node.parts import NodeParts
from kohakuterrarium.llm.profiles.api_keys import (
    clear_api_key_resolver,
    register_api_key_resolver,
)
from kohakuterrarium.llm.profiles.compact_model import follow_host
from kohakuterrarium.llm.codex.auth import (
    clear_codex_lender,
    clear_codex_resolver,
    register_codex_lender,
    register_codex_resolver,
)
from kohakuterrarium.serving.at_login.here import RunningHere, set_worker
from kohakuterrarium.serving.loop_watchdog import LoopWatchdog
from kohakuterrarium.serving.interpreter import tune_server_interpreter
from kohakuterrarium.studio.hooks import register_group_hooks
from kohakuterrarium.studio.identity.drive_settings import settings as _drive_settings
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.utils.config_dir import config_path, speaks_from
from kohakuterrarium.utils.fd_limit import raise_fd_limit
from kohakuterrarium.utils.logging import (
    configure_utf8_stdio,
    enable_stderr_logging,
    get_logger,
    set_level,
)

logger = get_logger(__name__)


def _lacks_settings(args: argparse.Namespace) -> bool:
    """Whether a setting that a worker needs is missing; says which."""
    missing = [
        flag
        for flag, value in (
            ("--host (or KT_HOST_URL)", args.host),
            ("--token (or KT_HOST_TOKEN)", args.token),
            ("--name (or KT_CLIENT_NAME)", args.name),
        )
        if not value
    ]
    if missing:
        print(
            "lab-client: missing required configuration: " + ", ".join(missing),
            file=sys.stderr,
        )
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
    if args.log_level == "INFO" and cfg.get("log_level"):
        args.log_level = cfg["log_level"]

    # Set the config home before any configuration consumer first resolves it.
    if args.home_dir:
        os.environ["KT_CONFIG_DIR"] = args.home_dir

    if _lacks_settings(args):
        return 2
    set_worker(RunningHere(config_path(), _settings_to_keep(args), environment))

    # The logger may initialize before this command sets the environment, so
    # install stderr logging explicitly rather than relying on KT_LOG_STDERR.
    os.environ.setdefault("KT_LOG_STDERR", "1")
    configure_utf8_stdio(log=True)
    raise_fd_limit(log=True)
    tune_server_interpreter()
    set_level(args.log_level)
    enable_stderr_logging(args.log_level)
    undo = speaks_from("worker")
    try:
        asyncio.run(_run_worker(args))
        return 0
    except KeyboardInterrupt:
        print("\nworker interrupted, exiting.")
        return 0
    except Exception as e:
        print(f"lab-client failed: {e}", file=sys.stderr)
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
) -> AsyncIterator[RunningWorker]:
    """A worker of the host that ``config`` names, connected while the block runs.

    ``drive_kwargs`` are the engine's Drive settings, else those of this machine.
    """
    client = ClientConnector(
        config, WebSocketTransport(), framework_version=__version__
    )
    # Drive settings are node-local; invalid or disabled settings resolve to a
    # Drive-disabled engine rather than preventing worker startup.
    register_group_hooks()
    if drive_kwargs is None:
        drive_kwargs = _drive_settings.resolve_drive_kwargs()
    engine = Terrarium(served=True, **drive_kwargs)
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
    register_api_key_resolver(identity_cache.sync_api_key)
    # Codex uses the same cache path to avoid falling back to the worker-local,
    # intentionally isolated OAuth store.
    register_codex_resolver(identity_cache.sync_codex_tokens)
    register_codex_lender(identity_cache.renew_codex_tokens)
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
        prepare_compactions=parts.runtime.prepare_compactions,
    )
    follow_host(parts.runtime.host_compact_model)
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
            clear_api_key_resolver()
        except Exception:  # pragma: no cover - defensive
            pass
        try:
            clear_codex_resolver()
            clear_codex_lender()
        except Exception:  # pragma: no cover - defensive
            pass
        follow_host(None)
        await parts.end_streams()
        await client.stop()
        parts.close()
        session_attacher.shelf.close()
        await engine.shutdown()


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

        signal.signal(signal.SIGINT, _on_sigint_win)
    else:

        def _on_signal_posix():
            """Request worker shutdown from a POSIX signal handler."""
            stop_event.set()

        loop.add_signal_handler(signal.SIGTERM, _on_signal_posix)
        loop.add_signal_handler(signal.SIGINT, _on_signal_posix)

    if meant := address_meant(args.host):
        print(
            f"Nothing listens at {args.host}. If this is the computer of the host, "
            f"use --host {meant}",
            file=sys.stderr,
        )
    joined = asyncio.Event()

    async def work() -> None:
        """Be a worker of the host until the stop."""
        async with running_worker(config, session_dir=args.session_dir or None):
            joined.set()
            # ``name`` is reserved by LogRecord, so the context uses client_name.
            logger.info("lab-client connected", client_name=args.name, host=args.host)
            print(f"lab-client {args.name!r} connected to {args.host}")
            if sys.stdout.isatty() and (
                note := login_note(args.name, bool(args.home_dir))
            ):
                print(note)
            try:
                await stop_event.wait()
            except (asyncio.CancelledError, KeyboardInterrupt):
                # Some platforms still surface Ctrl+C directly; defer it so
                # cleanup can await.
                pass

    watchdog = LoopWatchdog()
    watchdog.start()
    working = asyncio.create_task(work())
    stopping = asyncio.create_task(stop_event.wait())
    try:
        await asyncio.wait({working, stopping}, return_when=asyncio.FIRST_COMPLETED)
        if stopping.done() and not joined.is_set():
            # The host was not there yet, or not set up.
            working.cancel()
            await asyncio.wait({working})
        else:
            await working
    except asyncio.CancelledError:
        # Ctrl+C on some platforms; a worker that has joined leaves in order below.
        if not joined.is_set():
            raise
    finally:
        stopping.cancel()
        working.cancel()
        await asyncio.gather(working, return_exceptions=True)
        watchdog.stop()


__all__ = ["RunningWorker", "lab_client_cli", "running_worker"]
