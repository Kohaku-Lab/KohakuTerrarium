"""A KT server on demand: the one ``kt serve`` runs, started in the background when none is
(``kt ui --daemon``). Started this way it stops by itself once unused (``--idle-exit``).
"""

import argparse
import os
import time

import httpx

from kohakuterrarium.cli.serve.serve import (
    _apply_host_layered_config,
    _current_runtime,
    _is_recorded,
    _load_state,
    _remove_runtime_files,
    _save_state,
    _spawn_server_process,
    _wait_until_bound,
    explain_mismatch,
    log_path,
    loopback_url,
    start_lock,
)
from kohakuterrarium.cli.serve.unrecorded import address_without_record
from kohakuterrarium.cli.words import say
from kohakuterrarium.llm.scripted_server import require_scripted_server
from kohakuterrarium.utils.process.identity import Match, is_running

# a server started on demand (``kt ui --daemon``, ``kt attach``) stops this long after its
# last session has gone
ON_DEMAND_IDLE_EXIT = 120.0


def _touch(url: str) -> bool:
    """One request to the server (it counts as use, so an idle one does not stop under the
    caller); whether it answered."""
    try:
        token = os.environ.get("KT_HOST_TOKEN")
        headers = {"X-KT-Host-Token": token} if token else {}
        httpx.get(
            f"{url}/api/sessions/active", headers=headers, timeout=5, trust_env=False
        )
        return True
    except httpx.HTTPError:
        return False


def _running(state: dict) -> dict:
    url = loopback_url(str(state.get("url", "")))
    return {"url": url, "started": False, "version": str(state.get("version", ""))}


def ensure_server(idle_exit: float = ON_DEMAND_IDLE_EXIT) -> dict:
    """The running KT server, started in the background when none is (with the configured
    host and port, stopping itself once ``idle_exit`` seconds pass with no session and no
    use).

    Returns ``{"url", "started", "version"}``: ``started`` when this call started it, and the
    version it runs (to tell a server older than this install). Raises RuntimeError when it
    could not start. Two callers at once start one server (a lock in the run directory).
    """
    with start_lock():
        runtime = _current_runtime()
        if runtime["alive"]:
            found = _running(runtime["state"])
            require_scripted_server(found["url"])
            _touch(found["url"])
            return found
        if runtime["found"] is Match.UNKNOWN:
            raise RuntimeError(explain_mismatch(runtime["pid"], runtime["found"]))
        if runtime["pid"]:
            _remove_runtime_files()
        args = argparse.Namespace(host="127.0.0.1", port=8001)
        _apply_host_layered_config(args)
        pid = _spawn_server_process(
            args.host, args.port, False, "INFO", idle_exit=idle_exit
        )
        recorded = _is_recorded(
            pid, host=args.host, port=args.port, dev=False, log_level="INFO"
        )
        if not recorded:
            url = address_without_record(pid, args.host, args.port)
            if url:
                return {**_running({"url": url}), "started": True}
        # marked as started on demand (``kt serve start`` / ``status`` say it stops itself)
        _save_state({**_load_state(), "idle_exit": idle_exit})
        status = _wait_until_bound(pid, timeout=60.0)
        if status == "dead":
            _remove_runtime_files()
            failed = "The KT server did not start. Its log: {path}"
            raise RuntimeError(say(failed, path=log_path()))
        found = _running(_load_state())
        if not found["url"]:
            found["url"] = loopback_url(f"http://{args.host}:{args.port}")
        # a slow start may not listen yet: wait for it to answer
        for _ in range(120):
            if _touch(found["url"]):
                return {**found, "started": True}
            if not is_running(pid):
                break
            time.sleep(0.5)
        silent = "The KT server does not answer. Its log: {path}"
        raise RuntimeError(say(silent, path=log_path()))


__all__ = ["ON_DEMAND_IDLE_EXIT", "ensure_server"]
