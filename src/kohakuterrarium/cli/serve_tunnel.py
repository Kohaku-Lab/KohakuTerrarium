"""``kt serve tunnel``: use this computer's KT from a phone, managed in the terminal."""

import argparse
import getpass
import sys
import time
from collections.abc import Callable
from typing import Any

import httpx

from kohakuterrarium.cli.qr_terminal import print_qr
from kohakuterrarium.utils.host_api import ports as announced_ports
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.remote_control_key import sign_request

_BASE = "/api/remote-access"
_POLL_SECONDS = 1.0
# Fixed addresses, which open again when KT starts.
_REOPENING = ("cloudflare_fixed", "ngrok")
DEFAULT_WAY = "home"
WAYS = ("home", "cloudflare-quick", "cloudflare-fixed", "ngrok")

# What the server reports, in words.
REASONS = {
    "desktop_only": "the desktop app answers no page but its own window",
    "download_failed": "the program could not be downloaded",
    "failed": "it failed; see `kt serve logs`",
    "fingerprint_wrong": "the program is not the published one, so it was deleted",
    "key_invalid": "this does not look like an ngrok key",
    "key_refused": "ngrok did not accept the key; run `kt serve tunnel forget ngrok`",
    "login_failed": "the login at Cloudflare was not finished",
    "name_invalid": "this is not a name like kt.example.com",
    "name_taken": "your domain already uses this name; choose another one",
    "network_changed": "this computer has another network address now",
    "only_at_computer": "the server does not listen on this computer's 127.0.0.1",
    "ngrok_missing": "ngrok is not installed; get it from https://ngrok.com/download",
    "ngrok_refused": "ngrok refused; see the code at https://ngrok.com/docs/errors",
    "no_network": "this computer is not on a network",
    "not_needed": "this KT has a login or is protected by you, so no page needs a code",
    "not_open": "it is not open; run `kt serve tunnel` first",
    "not_supported": "there is no cloudflared for this computer",
    "not_protected": "KT could get in without pairing, so it was closed at once",
    "entrance_stopped": "the entrance stopped",
    "open_elsewhere": "another KohakuTerrarium on this computer has it open",
    "page_invalid": "this is not an address like https://kt.example.com",
    "program_missing": "its program is not on this computer",
    "request_over": "the device no longer waits",
    "setup_failed": "the setup failed; see `kt serve logs`",
    "tunnel_ended": "the tunnel program ended",
    "tunnel_failed": "the tunnel gave no address; see `kt serve logs`",
    "unreachable": "KT could not reach its own address",
    "wrong_domain": "the login at Cloudflare is for another domain",
}


class _Refused(Exception):
    """The server answered that it will not do this."""


class _Server:
    """The running server's switch, reached with the config folder's key."""

    def __init__(self, url: str) -> None:
        self.url = url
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
            case "forget":
                way = _way_id(args.forgotten_way)
                server.ask("DELETE", f"/ways/{way}/setup")
                print("Forgotten here. The address stays in your account there.")
            case "page":
                return _allow_page(server, args.page)
            case "allow-public":
                server.ask("POST", "/public", {"allow": True})
                print(
                    "Allowed: requests from the internet reach this KT without a login."
                )
                print(
                    "Your own tunnel or proxy decides who gets in. Undo: refuse-public"
                )
            case "refuse-public":
                server.ask("POST", "/public", {"allow": False})
                print("Requests from the internet are refused while KT has no login.")
            case "remove":
                server.ask("DELETE", f"/devices/{args.device}")
                print("Removed. That device has to pair again.")
            case _:
                return _open_and_pair(server, status, _way_id(args.way))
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
    if status["state"] in ("closed", "waiting") or status["way"] != way:
        if not _have_program(server, status, way) or not _set_up(server, way):
            return 1
        if way == "cloudflare_quick":
            print("Experimental. Everything passes through Cloudflare, which can read")
            print("it, and Cloudflare does not promise that the address keeps working.")
        print("Opening and checking the address ...")
        status = server.ask("POST", "/open", {"way": way})
    while status["state"] in ("opening", "checking"):
        time.sleep(_POLL_SECONDS)
        status = server.ask("GET")
    if status["state"] in ("closed", "waiting"):
        reason = status["reason"]
        said = _reason(reason, status["reason_detail"]) if reason else "it was closed"
        print(f"Not open: {said}.")
        return 1
    if status["code"] is None and status["request"] is None:
        status = server.ask("POST", "/code")
    if status["code"]:
        _print_code(status["code"])
    if not sys.stdin.isatty():
        return 0
    if not _wait_and_ask(server, lambda now: now["code"]):
        return 1
    print("Allowed. See it with `kt serve tunnel status`.")
    print("It stays open until `kt serve tunnel close` or until KT stops.")
    if way in _REOPENING:
        print("When KT starts again, it opens by itself.")
    return 0


def _allow_page(server: _Server, page: str) -> int:
    """Show the code for a page of another website and ask about the page."""
    here = {"page": page, "here": server.url}
    code = server.ask("POST", "/pages/code", here)["pages"]["code"]
    print("On the page of the other KohakuTerrarium, add this one as a server and")
    print(f"enter this code:\n\n    {code['text']}\n")
    if code["link"]:
        if not code["only_here"]:
            print_qr(code["link"])
        where = " in a browser on this computer" if code["only_here"] else ""
        print(f"Or open this link{where}: {code['link']}")
    print("The code is valid for 5 minutes and for one page.")
    if not sys.stdin.isatty():
        return 0
    if not _wait_and_ask(server, lambda now: now["pages"]["code"]):
        return 1
    print("Allowed, in that browser. See it with `kt serve tunnel status`.")
    return 0


def _have_program(server: _Server, status: dict[str, Any], way: str) -> bool:
    """Whether the way's program is there, after asking to download it if not."""
    download = _part(status, way, "download")
    missing = _part(status, way, "missing")
    if download is None and missing in ("ngrok_missing", "not_supported"):
        print(f"Not open: {REASONS[missing]}.")
        return False
    if download is None:
        return True
    size = download["size"] / 1e6
    print(f"This way needs {download['name']}, a program by Cloudflare.")
    print(f"KT would download it from {download['source']} ({size:.0f} MB) and check")
    print("its fingerprint. Cloudflare's terms apply: cloudflare.com/website-terms")
    if not sys.stdin.isatty():
        print("Not downloaded: run this in a terminal to answer.")
        return False
    if input("Download it? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Not downloaded.")
        return False
    status = server.ask("POST", f"/ways/{way}/download")
    download = _part(status, way, "download")
    while download is not None and download["done"] is not None:
        print(f"\r  {download['done'] / 1e6:.0f} of {size:.0f} MB", end="", flush=True)
        time.sleep(_POLL_SECONDS)
        download = _part(server.ask("GET"), way, "download")
    print()
    if download is not None:
        reason = download["reason"]
        print(f"Not downloaded: {REASONS.get(reason, reason)}.")
    return download is None


def _set_up(server: _Server, way: str) -> bool:
    """Whether the way's fixed address is ready, after asking for what is missing."""
    while (setup := _part(server.ask("GET"), way, "setup")) is not None:
        if setup["reason"]:
            print(f"Not done: {_reason(setup['reason'], setup['detail'])}.")
        if not sys.stdin.isatty():
            print("Not set up: run this in a terminal to answer.")
            return False
        match setup["step"]:
            case "login":
                input("Press Enter to log in at Cloudflare and choose a domain. ")
                server.ask("POST", f"/ways/{way}/login")
            case "name":
                print("The address needs a name of your domain that is still free.")
                name = input("Name, for example kt.example.com: ")
                server.ask("POST", f"/ways/{way}/setup", {"name": name})
            case _:
                print(
                    "Copy the key: https://dashboard.ngrok.com/get-started/your-authtoken"
                )
                key = getpass.getpass("Key (it is not shown): ")
                name = input("Address of a paid plan, or Enter for your own free one: ")
                server.ask("POST", f"/ways/{way}/setup", {"key": key, "name": name})
        _wait_for_setup(server, way)
    return True


def _wait_for_setup(server: _Server, way: str) -> None:
    """Wait until the running step is over."""
    link = None
    while True:
        setup = _part(server.ask("GET"), way, "setup")
        if setup is None or not setup["busy"]:
            return
        if setup["link"] and setup["link"] != link:
            link = setup["link"]
            print(f"If no browser opened, open this page: {link}")
        time.sleep(_POLL_SECONDS)


def _part(status: dict[str, Any], way: str, part: str) -> Any:
    ways = [entry for entry in status["ways"] if entry["id"] == way]
    return ways[0][part] if ways else None


def _way_id(name: str) -> str:
    return name.replace("-", "_")


def _reason(reason: str, detail: str) -> str:
    said = REASONS.get(reason, reason)
    return f"{said} ({detail})" if detail else said


def _print_code(code: dict[str, Any]) -> None:
    print_qr(code["link"])
    print(f"\nScan it with the phone, or open there: {code['link']}")
    print("The code is valid for 5 minutes and for one device.")


def _wait_and_ask(server: _Server, code_of: Callable[[dict], Any]) -> bool:
    """Ask about the device or page that brings the code; whether it was allowed."""
    while True:
        status = server.ask("GET")
        request = status["request"]
        if request is not None:
            break
        if code_of(status) is None:
            print("The code is over. Run the command again for a new one.")
            return False
        time.sleep(_POLL_SECONDS)
    device = request["device"] or "an unknown device"
    if request["page"]:
        device = f"The website {request['page']} ({device})"
    print(f"\n{device} wants to use this computer. Its screen must show:")
    print(f"\n    {request['number']}\n")
    allow = input("Same number, and allow it? [y/N] ").strip().lower() in ("y", "yes")
    server.ask("POST", f"/requests/{request['id']}", {"allow": allow})
    if not allow:
        print("Refused.")
    return allow


def _print_status(status: dict[str, Any]) -> None:
    print(f"Use from outside: {status['state']}")
    if status["address"]:
        print(f"  address: {status['address']}")
    if status["reason"]:
        said = _reason(status["reason"], status["reason_detail"])
        tail = "; trying again by itself" if status["state"] == "waiting" else ""
        print(f"  not open because {said}{tail}")
    for device in status["devices"]:
        used = time.strftime("%Y-%m-%d %H:%M", time.localtime(device["used_at"]))
        now = "connected" if device["connected"] else f"last used {used}"
        now += ", not used for 90 days" if device["unused"] else ""
        name = device["name"] or "unknown device"
        name = f"{device['page']}, {name}" if device["page"] else name
        print(f"  {device['id']}  {name}  ({now})")
    if not status["devices"]:
        print("  no paired devices")
    public = status["public"]
    if public["allowed"] and not public["login"]:
        print(
            "Requests from the internet reach this KT without a login (allow-public)."
        )
    elif public["refused"]:
        name = public["refused"]["name"] or "a tunnel"
        print(
            f"A request from the internet through {name} was refused: KT has no login."
        )
        print("If something else checks who gets in: kt serve tunnel allow-public")
    page = status["pages"]["refused"]
    if page:
        print(f"Refused: {page['count']} requests of the website {page['name']}.")
        print("If it is yours: kt serve tunnel page")


def add_tunnel_subparser(serve_sub: Any) -> None:
    """Register ``kt serve tunnel`` and its actions."""
    parser = serve_sub.add_parser(
        "tunnel", help="Use this computer's KT from a phone (pair with a QR code)"
    )
    parser.set_defaults(tunnel_action="open")
    parser.add_argument(
        "--way",
        choices=WAYS,
        default=DEFAULT_WAY,
        help="home: the home network; cloudflare-quick: a temporary address on the "
        "internet through Cloudflare (experimental); cloudflare-fixed: a name of your "
        "own domain at Cloudflare; ngrok: the address of your ngrok account",
    )
    parser.add_argument("--home-dir", default="", help="config home of the server")
    actions = parser.add_subparsers(dest="tunnel_action")
    actions.add_parser("status", help="Show the address and the paired devices")
    actions.add_parser("close", help="Close it; no other device gets in")
    forget = actions.add_parser("forget", help="Set a fixed address up again")
    forget.add_argument(
        "forgotten_way", metavar="way", choices=("cloudflare-fixed", "ngrok")
    )
    page = actions.add_parser(
        "page", help="Let a page of another website use this KT, with a code"
    )
    page.add_argument(
        "page",
        nargs="?",
        default="",
        help="its address, for example https://kt.example.com: adds a link and QR code",
    )
    actions.add_parser(
        "allow-public", help="Let your own tunnel or proxy reach KT without a login"
    )
    actions.add_parser("refuse-public", help="Undo allow-public")
    remove = actions.add_parser("remove", help="Remove a paired device")
    remove.add_argument("device", help="its id, as shown by status")


__all__ = ["add_tunnel_subparser", "serve_tunnel_cli"]
