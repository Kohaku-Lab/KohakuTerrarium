"""``kt serve tunnel``: use this computer's KT from a phone, managed in the terminal."""

import argparse
import sys
import time
from typing import Any

import httpx

from kohakuterrarium.cli.qr_terminal import print_qr
from kohakuterrarium.modules.sandbox.host_api import ports as announced_ports
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.remote_control_key import sign_request

_BASE = "/api/remote-access"
_POLL_SECONDS = 1.0
DEFAULT_WAY = "home"
WAYS = ("home",)

# What the server reports, in words.
REASONS = {
    "failed": "it failed; see `kt serve logs`",
    "network_changed": "this computer has another network address now",
    "only_at_computer": "the server does not listen on this computer's 127.0.0.1",
    "no_network": "this computer is not on a network",
    "not_open": "it is not open; run `kt serve tunnel` first",
    "not_protected": "KT could get in without pairing, so it was closed at once",
    "entrance_stopped": "the entrance stopped",
    "request_over": "the device no longer waits",
    "unreachable": "KT could not reach its own address",
    "unused": "no device used it for 12 hours",
}


class _Refused(Exception):
    """The server answered that it will not do this."""


class _Server:
    """The running server's switch, reached with the config folder's key."""

    def __init__(self, url: str) -> None:
        self._client = httpx.Client(base_url=url, timeout=15, trust_env=False)

    def ask(self, method: str, path: str = "", body: dict | None = None) -> dict:
        path = _BASE + path
        signed = sign_request(config_dir() / "remote-access", method, path)
        answer = self._client.request(method, path, json=body, headers=signed)
        try:
            data = answer.json()
        except ValueError:
            data = {}
        if answer.is_success and isinstance(data, dict) and "ways" in data:
            return data
        if answer.status_code == 401:
            raise _Refused("the server uses another config folder; name it: --home-dir")
        detail = data.get("detail") if isinstance(data, dict) else None
        error = detail.get("error", "") if isinstance(detail, dict) else ""
        fallback = f"the server answered {answer.status_code}"
        raise _Refused(REASONS.get(error) or error or fallback)


def _find_server(url: str | None) -> tuple[_Server, dict[str, Any]] | None:
    """The first server that accepts this config folder's key, and its status."""
    urls = [url] if url else []
    urls += [f"http://127.0.0.1:{port}" for port in announced_ports()]
    refusal: _Refused | None = None
    for candidate in dict.fromkeys(urls):
        server = _Server(candidate)
        try:
            return server, server.ask("GET")
        except httpx.HTTPError:
            continue
        except _Refused as exc:
            refusal = refusal or exc
    if refusal is not None:
        raise refusal
    return None


def serve_tunnel_cli(args: argparse.Namespace, url: str | None) -> int:
    """Run one ``kt serve tunnel`` action against the running server at ``url``."""
    try:
        found = _find_server(url)
        if found is None:
            print("KohakuTerrarium is not running. Start it with: kt serve start")
            return 1
        server, status = found
        match args.tunnel_action:
            case "status":
                _print_status(status)
            case "close":
                server.ask("POST", "/close")
                print("Closed. No other device can reach this computer's KT now.")
            case "remove":
                server.ask("DELETE", f"/devices/{args.device}")
                print("Removed. That device has to pair again.")
            case _:
                return _open_and_pair(server, status, args.way)
    except _Refused as exc:
        print(f"Not done: {exc}.")
        return 1
    except httpx.HTTPError as exc:
        print(f"The server does not answer: {exc}")
        return 1
    except KeyboardInterrupt:
        print("\nStill open. Close it with: kt serve tunnel close")
    return 0


def _open_and_pair(server: _Server, status: dict[str, Any], way: str) -> int:
    if status["state"] == "closed" or status["way"] != way:
        print("Opening and checking the address ...")
        status = server.ask("POST", "/open", {"way": way})
    while status["state"] in ("opening", "checking"):
        time.sleep(_POLL_SECONDS)
        status = server.ask("GET")
    if status["state"] == "closed":
        reason = status["reason"]
        print(f"Not open: {REASONS.get(reason, reason or 'it was closed')}.")
        return 1
    if status["code"] is None and status["request"] is None:
        status = server.ask("POST", "/code")
    if status["code"]:
        _print_code(status["code"])
    if not sys.stdin.isatty():
        return 0
    return _wait_for_device(server)


def _print_code(code: dict[str, Any]) -> None:
    print_qr(code["link"])
    print(f"\nScan it with the phone, or open there: {code['link']}")
    print("The code is valid for 5 minutes and for one device.")


def _wait_for_device(server: _Server) -> int:
    """Ask about the device that brings the code; returns when that is settled."""
    while True:
        status = server.ask("GET")
        request = status["request"]
        if request is not None:
            break
        if status["code"] is None:
            print("The code is over. Run `kt serve tunnel` again for a new one.")
            return 1
        time.sleep(_POLL_SECONDS)
    device = request["device"] or "an unknown device"
    print(f"\n{device} wants to use this computer. Its screen must show:")
    print(f"\n    {request['number']}\n")
    allow = input("Same number, and allow it? [y/N] ").strip().lower() in ("y", "yes")
    server.ask("POST", f"/requests/{request['id']}", {"allow": allow})
    if not allow:
        print("Refused.")
        return 1
    print("Allowed. See it with `kt serve tunnel status`.")
    print("It stays open until `kt serve tunnel close` or until KT stops.")
    return 0


def _print_status(status: dict[str, Any]) -> None:
    print(f"Use from outside: {status['state']}")
    if status["address"]:
        print(f"  address: {status['address']}")
    if status["reason"]:
        print(f"  closed because {REASONS.get(status['reason'], status['reason'])}")
    for device in status["devices"]:
        used = time.strftime("%Y-%m-%d %H:%M", time.localtime(device["used_at"]))
        now = "connected" if device["connected"] else f"last used {used}"
        print(f"  {device['id']}  {device['name'] or 'unknown device'}  ({now})")
    if not status["devices"]:
        print("  no paired devices")


def add_tunnel_subparser(serve_sub: Any) -> None:
    """Register ``kt serve tunnel`` and its actions."""
    parser = serve_sub.add_parser(
        "tunnel", help="Use this computer's KT from a phone (pair with a QR code)"
    )
    parser.set_defaults(tunnel_action="open")
    parser.add_argument(
        "--way", choices=WAYS, default=DEFAULT_WAY, help="home: the home network"
    )
    parser.add_argument("--home-dir", default="", help="config home of the server")
    actions = parser.add_subparsers(dest="tunnel_action")
    actions.add_parser("status", help="Show the address and the paired devices")
    actions.add_parser("close", help="Close it; no other device gets in")
    remove = actions.add_parser("remove", help="Remove a paired device")
    remove.add_argument("device", help="its id, as shown by status")


__all__ = ["add_tunnel_subparser", "serve_tunnel_cli"]
