"""``kt serve tunnel``: use this computer's KT from a phone, managed in the terminal."""

import argparse
import getpass
import sys
import time
from collections.abc import Callable
from typing import Any

import httpx

from kohakuterrarium.cli.parser.server import DEFAULT_WAY
from kohakuterrarium.cli.program_download import (
    show_progress,
    tell_download,
)
from kohakuterrarium.cli.qr_terminal import print_qr
from kohakuterrarium.cli.words import say
from kohakuterrarium.cli.words.layout import facts, wrapped
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.network.host_api import ports as announced_ports
from kohakuterrarium.utils.config_dir import config_dir, with_home
from kohakuterrarium.utils.network.remote_control_key import sign_request

_BASE = "/api/remote-access"
CLOSE = "kt serve tunnel close"
KNOWS_CODE = (
    "This computer also joined with the pass code of your home network once, and can "
    "still come in with it there. Make a new pass code: Settings > Machines > More."
)
_POLL_SECONDS = 1.0
# columns of a longer explanation
LINE = 78
NGROK_KEY_PAGE = "https://dashboard.ngrok.com/get-started/your-authtoken"
_STATES = {
    "open": "Use from other devices is open.",
    "opening": "Use from other devices is being opened.",
    "waiting": "Use from other devices is not reachable at the moment.",
}
# What opens again when KT starts.
_REOPENING = ("home", "cloudflare_fixed", "ngrok")

# What the server reports, in words.
REASONS = {
    "desktop_only": "the desktop app answers no page but its own window",
    "download_failed": "the program could not be downloaded",
    "failed": "it failed; see `{command}`",
    "fingerprint_wrong": "the program is not the published one, so it was deleted",
    "key_invalid": "this does not look like an ngrok key",
    "key_refused": "ngrok did not accept the key; run `{command}`",
    "library_unfit": "a library of KT does not fit; run `{command}`",
    "login_failed": "the login at Cloudflare was not finished",
    "name_needed": "the desktop app needs the address of your proxy",
    "name_invalid": "this is not a name like kt.example.com",
    "name_taken": "your domain already uses this name; choose another one",
    "network_changed": "this computer has another network address now",
    "not_known_here": "the server does not listen on this computer's 127.0.0.1",
    "ngrok_missing": "ngrok is not installed; get it from https://ngrok.com/download",
    "ngrok_refused": "ngrok refused; see the code at https://ngrok.com/docs/errors",
    "no_network": "this computer is not on a network",
    "not_connected": "the tunnel program has no connection at the moment",
    "not_needed": "this KT has a login or is protected by you, so no page needs a code",
    "not_open": "it is not open; run `{command}` first",
    "not_supported": "there is no cloudflared for this computer",
    "entrance_stopped": "the entrance stopped",
    "open_elsewhere": "another KohakuTerrarium on this computer has it open",
    "page_invalid": "this is not an address like https://kt.example.com",
    "program_missing": "its program is not on this computer",
    "request_over": "the device no longer waits",
    "setup_failed": "the setup failed; see `{command}`",
    "tunnel_ended": "the tunnel program ended",
    "tunnel_failed": "the tunnel gave no address; see `{command}`",
    "wrong_domain": "the login at Cloudflare is for another domain",
}

# The commands that a reason names; the others name the log.
_COMMANDS = {
    "library_unfit": "kt doctor",
    "key_refused": "kt serve tunnel forget ngrok",
    "not_open": "kt serve tunnel",
}


class _Refused(Exception):
    """The server answered that it will not do this."""


class _Server:
    """The running server's switch, reached with the config folder's key.

    With ``machines`` it is the one for other computers that run creatures, and what the
    server says of that side takes the place of what it says of devices.
    """

    def __init__(self, url: str, machines: bool = False) -> None:
        self.url = url
        self.machines = machines
        self.side = "/machines" if machines else ""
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
            return {**data, **data["machines"]} if self.machines else data
        if answer.status_code == 401:
            other = "the server uses another config folder; name it: --home-dir"
            raise _Refused(say(other))
        detail = data.get("detail") if isinstance(data, dict) else None
        error = detail.get("error", "") if isinstance(detail, dict) else ""
        fallback = say("the server answered {code}", code=answer.status_code)
        raise _Refused(_reason(error) or fallback)


def _named(args: argparse.Namespace) -> str:
    """The address that ``allow-public`` or ``refuse-public`` is about, if one was given."""
    by_name = args.tunnel_action in ("allow-public", "refuse-public")
    return args.name if by_name else ""


def _find_server(
    url: str | None, machines: bool, app_first: bool = False
) -> tuple[_Server, dict[str, Any]] | None:
    """The first server that accepts this config folder's key, and its status; with
    ``app_first`` that of the desktop app before another one."""
    urls = [url] if url else []
    urls += [f"http://127.0.0.1:{port}" for port in announced_ports()]
    refusal: _Refused | None = None
    found = None
    for candidate in dict.fromkeys(urls):
        server = _Server(candidate, machines)
        try:
            status = server.ask("GET")
        except httpx.HTTPError:
            continue
        except _Refused as exc:
            refusal = refusal or exc
            continue
        if not app_first or status["public"].get("app"):
            return server, status
        found = found or (server, status)
    if found is not None:
        return found
    if refusal is not None:
        raise refusal
    return None


def serve_tunnel_cli(args: argparse.Namespace, url: str | None) -> int:
    """Run one ``kt serve tunnel`` action against the running server at ``url``."""
    try:
        opens = args.tunnel_action in ("open", "close")
        found = _find_server(url, args.machines and opens, bool(_named(args)))
        if found is None:
            stopped = "KT is not running. Start it: {command}"
            print(say(stopped, command=with_home("kt serve start")))
            return 1
        server, status = found
        match args.tunnel_action:
            case "status":
                _print_status(status)
            case "close":
                way = args.closed_way or args.way
                body = {"way": _way_id(way)} if way else None
                now = server.ask("POST", f"{server.side}/close", body)
                if still := [o["address"] for o in now["openings"] if o["address"]]:
                    left = "Closed. Still open: {addresses}"
                    print(say(left, addresses=", ".join(still)))
                    return 0
                devices = "Closed. No other device can reach this computer's KT now."
                afar = "Closed. Computers in other networks are away until it opens."
                print(say(afar if server.machines else devices))
            case "forget":
                way = _way_id(args.forgotten_way)
                server.ask("DELETE", f"/ways/{way}/setup")
                print(say("Forgotten here. The address stays in your account there."))
            case "page":
                return _allow_page(server, args.page)
            case "allow-public" | "refuse-public" if status["public"].get("app"):
                allow = args.tunnel_action == "allow-public"
                return _answer_at(server, status["public"], args.name, allow)
            case "allow-public" | "refuse-public" if args.name:
                every = "This is no desktop app: it lets in every address or none. Run: {command}"
                command = f"kt serve tunnel {args.tunnel_action}"
                print(say(every, command=with_home(command)))
                return 1
            case "allow-public":
                server.ask("POST", "/public", {"allow": True})
                open_now = (
                    "Allowed: requests from the internet reach this KT without a login."
                )
                yours = "Your own tunnel or proxy decides who gets in. Undo: {command}"
                print(say(open_now))
                print(say(yours, command=with_home("kt serve tunnel refuse-public")))
            case "refuse-public":
                server.ask("POST", "/public", {"allow": False})
                refused = (
                    "Requests from the internet are refused while KT has no login."
                )
                print(say(refused))
            case "remove":
                paired = [one["id"] for one in status["machines"]["machines"]]
                kind = "machines" if args.device in paired else "devices"
                now = server.ask("DELETE", f"/{kind}/{args.device}")
                print(say("Removed. That device has to pair again."))
                if now.get("knows_code"):
                    _print_wrapped(KNOWS_CODE)
            case _:
                way = _way_id(args.way or DEFAULT_WAY)
                if server.machines and way == "home":
                    way = "cloudflare_quick"
                return _open_and_pair(server, status, way)
    except _Refused as exc:
        print(say("Not done: {reason}.", reason=exc))
        return 1
    except httpx.HTTPError as exc:
        print(say("The server does not answer: {error}", error=exc))
        return 1
    except KeyboardInterrupt:
        still = "\nStill open. Close it with: {command}"
        print(say(still, command=with_home("kt serve tunnel close")))
    return 0


def _answer_at(server: _Server, public: dict[str, Any], name: str, allow: bool) -> int:
    """Have the desktop app answer under ``name`` or not; without one it says how."""
    if not name and allow:
        refused = public["refused"]
        name = refused["name"] if refused else "my-pc.tail1234.ts.net"
        which = (
            "The desktop app needs the address of your proxy, for example: {command}"
        )
        print(say(which, command=with_home(f"kt serve tunnel allow-public {name}")))
        return 1
    now = server.ask("POST", "/public", {"allow": allow, "name": name})["public"]
    if not now["names"]:
        print(say("The desktop app answers its own window only."))
    for one in now["names"]:
        print(say("The desktop app answers at {name} without a login.", name=one))
        yours = "Your own tunnel or proxy decides who gets in. Undo: {command}"
        undo = with_home(f"kt serve tunnel refuse-public {one}")
        print(say(yours, command=undo))
    return 0


def _open_and_pair(server: _Server, status: dict[str, Any], way: str) -> int:
    now = _opening(status, way)
    if _is_not_there(now):
        if not _have_program(server, status, way) or not _set_up(server, way):
            return 1
        if way == "cloudflare_quick":
            _print_wrapped(
                "Experimental. Everything passes through Cloudflare, which can read "
                "it, and Cloudflare does not promise that the address keeps working."
            )
        temporary = "Opening the address, which takes up to a minute ..."
        is_new = way == "cloudflare_quick"
        print(say(temporary if is_new else "Opening the address ..."))
        status = server.ask("POST", f"{server.side}/open", {"way": way})
    elif now["state"] == "waiting":
        _print_reason(now)
    now = _opening(status, way)
    while now["state"] != "open" and not _is_not_there(now):
        time.sleep(_POLL_SECONDS)
        status = server.ask("GET")
        now = _opening(status, way)
    if _is_not_there(now):
        said = _reason(now["reason"], now["reason_detail"]) or say("it was closed")
        print(say("Not open: {reason}.", reason=said))
        _print_other_program(status, way)
        return 1
    _print_other_program(status, way)
    if status["code"] is None and status["request"] is None:
        body = {} if server.machines else None
        status = server.ask("POST", f"{server.side}/code", body)
    if code := status["code"]:
        link = next((one for one in code["links"] if one["way"] == way), code)
        (_print_command if server.machines else _print_code)({**code, **link})
    if not is_terminal(sys.stdin):
        return 0
    if not _wait_and_ask(server, lambda now: now["code"]):
        return 1
    print(
        say(
            "Allowed. See it with: {command}",
            command=with_home("kt serve tunnel status"),
        )
    )
    stays = "It stays open until KT stops, or until: {command}"
    close = "kt serve tunnel --machines close" if server.machines else CLOSE
    if len(server.ask("GET")["openings"]) > 1:
        close += f" --way {way.replace('_', '-')}"
    print(say(stays, command=with_home(close)))
    if way in _REOPENING:
        print(say("When KT starts again, it opens by itself."))
    return 0


def _opening(status: dict[str, Any], way: str) -> dict[str, Any]:
    """What became of a way, which may be one of several."""
    nothing = {"state": "closed", "address": None, "reason": None, "reason_detail": ""}
    return next((one for one in status["openings"] if one["way"] == way), nothing)


def _is_not_there(opening: dict[str, Any]) -> bool:
    """Whether there is no address, not even one that KT is just opening or has lost."""
    lost = opening["state"] == "waiting" and not opening["address"]
    return opening["state"] == "closed" or lost


def _allow_page(server: _Server, page: str) -> int:
    """Show the code for a page of another website and ask about the page."""
    here = {"page": page, "here": server.url}
    code = server.ask("POST", "/pages/code", here)["pages"]["code"]
    _print_wrapped(
        "On the page of the other KohakuTerrarium, add this one as a server and "
        "enter this code:"
    )
    print(f"\n    {code['text']}\n")
    if code["link"]:
        if not code["only_here"]:
            print_qr(code["link"])
        here = "Or open this link in a browser on this computer: {url}"
        anywhere = "Or open this link: {url}"
        print(say(here if code["only_here"] else anywhere, url=code["link"]))
    print(say("The code is valid for 5 minutes and for one page."))
    if not is_terminal(sys.stdin):
        return 0
    if not _wait_and_ask(server, lambda now: now["pages"]["code"]):
        return 1
    allowed = "Allowed, in that browser. See it with: {command}"
    print(say(allowed, command=with_home("kt serve tunnel status")))
    return 0


def _have_program(server: _Server, status: dict[str, Any], way: str) -> bool:
    """Whether the way's program is there, after downloading it if not."""
    download = _part(status, way, "download")
    missing = _part(status, way, "missing")
    if download is None and missing in ("ngrok_missing", "not_supported"):
        print(say("Not open: {reason}.", reason=_reason(missing)))
        return False
    if download is None:
        return True
    size = download["size"]
    tell_download(download["name"], download["source"], size)
    status = server.ask("POST", f"/ways/{way}/download")
    download = _part(status, way, "download")
    while download is not None and download["done"] is not None:
        show_progress(download["done"], size)
        time.sleep(_POLL_SECONDS)
        download = _part(server.ask("GET"), way, "download")
    print()
    if download is not None:
        why = _reason(download["reason"])
        print(say("Not downloaded: {reason}.", reason=why))
    return download is None


def _set_up(server: _Server, way: str) -> bool:
    """Whether the way's fixed address is ready, after asking for what is missing."""
    while (setup := _part(server.ask("GET"), way, "setup")) is not None:
        if setup["reason"]:
            why = _reason(setup["reason"], setup["detail"])
            print(say("Not done: {reason}.", reason=why))
        if not is_terminal(sys.stdin):
            print(say("Not set up: run this in a terminal to answer."))
            return False
        match setup["step"]:
            case "login":
                input(say("Press Enter to log in at Cloudflare and choose a domain. "))
                server.ask("POST", f"/ways/{way}/login")
            case "name":
                free = "The address needs a name of your domain that is still free."
                print(say(free))
                name = input(say("Name, for example kt.example.com: "))
                server.ask("POST", f"/ways/{way}/setup", {"name": name})
            case _:
                print(say("Copy the key: {url}", url=NGROK_KEY_PAGE))
                key = getpass.getpass(say("Key (it is not shown): "))
                plan = "Address of a paid plan, or Enter for your own free one: "
                name = input(say(plan))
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
            print(say("If no browser opened, open this page: {url}", url=link))
        time.sleep(_POLL_SECONDS)


def _part(status: dict[str, Any], way: str, part: str) -> Any:
    ways = [entry for entry in status["ways"] if entry["id"] == way]
    return ways[0].get(part) if ways else None


def _way_id(name: str) -> str:
    return name.replace("-", "_")


def _reason(reason: str | None, detail: str = "") -> str:
    command = with_home(_COMMANDS.get(reason, "kt serve logs"))
    known = reason in REASONS
    said = say(REASONS[reason], command=command) if known else reason or ""
    return f"{said} ({detail})" if said and detail else said


def _print_wrapped(sentence: str, **values: str) -> None:
    told, command = say(sentence, **values), values.get("command", "")
    print("\n".join(wrapped(told, LINE, whole=command)))


def _print_code(code: dict[str, Any]) -> None:
    print_qr(code["link"])
    print(say("\nScan it with the phone, or open there: {url}", url=code["link"]))
    print(say("Or enter this code there: {code}", code=code["text"]))
    print(say("The code is valid for 5 minutes and for one device."))


def _print_command(code: dict[str, Any]) -> None:
    """How the other computer joins."""
    print(say("\nRun this on the other computer, which needs KT:"))
    print(f"\n    {code['command']}\n")
    _print_wrapped(
        "Or there: Settings > Machines > Join another KohakuTerrarium. Address: "
        "{address}, code: {code}",
        address=code["address"],
        code=code["text"],
    )
    print(say("The code is valid for 5 minutes and for one computer."))


def _wait_and_ask(server: _Server, code_of: Callable[[dict], Any]) -> bool:
    """Ask about the device or page that brings the code; whether it was allowed."""
    while True:
        status = server.ask("GET")
        request = status["request"]
        if request is not None:
            break
        if code_of(status) is None:
            print(say("The code has expired. Run the command again for a new one."))
            return False
        time.sleep(_POLL_SECONDS)
    device = request["device"] or say("an unknown device")
    if request["page"]:
        site = "The website {page} ({device})"
        device = say(site, page=request["page"], device=device)
    wants = "\n{device} wants to use this computer. Its screen must show:"
    joins = "\n{device} wants to run creatures of this KT. It must show:"
    print(say(joins if request["machine"] else wants, device=device))
    print(f"\n    {request['number']}\n")
    answer = input(say("Same number, and allow it? [y/N] "))
    allow = answer.strip().lower() in ("y", "yes")
    server.ask("POST", f"/requests/{request['id']}", {"allow": allow})
    if not allow:
        print(say("Refused."))
    return allow


def _print_other_program(status: dict[str, Any], way: str) -> None:
    """Say it when ``kt mcp-serve`` has the address of a way open at the same time."""
    stop = _part(status, way, "stop_other")
    if not stop:
        return
    either = (
        "`kt mcp-serve` has this address open too, so a device may reach either of the "
        "two. To stop that one: {command}"
    )
    only_one = (
        "`kt mcp-serve` has this address open too, and ngrok leads it to only one of "
        "the two. To stop that one: {command}"
    )
    _print_wrapped(only_one if way == "ngrok" else either, command=stop)


def _print_reason(opening: dict[str, Any]) -> None:
    said = _reason(opening["reason"], opening["reason_detail"])
    again = "Not open because {reason}; trying again by itself."
    waits = opening["state"] == "waiting"
    print("  " + say(again if waits else "Not open: {reason}.", reason=said))


def _print_status(status: dict[str, Any]) -> None:
    print(say(_STATES.get(status["state"], "Use from other devices is closed.")))
    for one in status["openings"]:
        if one["address"]:
            print("\n".join(facts([(say("address"), one["address"])])))
        if one["reason"]:
            _print_reason(one)
        _print_other_program(status, one["way"])
    for device in status["devices"]:
        used = time.strftime("%Y-%m-%d %H:%M", time.localtime(device["used_at"]))
        last = say("last used {time}", time=used)
        now = [say("connected") if device["connected"] else last]
        now += [say("not used for 90 days")] if device["unused"] else []
        name = device["name"] or say("an unknown device")
        name = f"{device['page']}, {name}" if device["page"] else name
        print(f"  {device['id']}  {name}  ({', '.join(now)})")
    if not status["devices"]:
        print("  " + say("No device is paired."))
    _print_machines(status["machines"])
    public = status["public"]
    for name in () if public["login"] else public.get("names", ()):
        print(say("The desktop app answers at {name} without a login.", name=name))
    if public["allowed"] and not public["login"] and not public.get("app"):
        reach = (
            "Requests from the internet reach this KT without a login (allow-public)."
        )
        print(say(reach))
    elif public["refused"]:
        asked = public["refused"]["name"]
        name = asked or say("a tunnel")
        command = "kt serve tunnel allow-public"
        command += f" {asked}" if public.get("app") else ""
        refused = (
            "A request from the internet through {name} was refused: KT has no login."
        )
        checked = "If something else checks who gets in: {command}"
        print(say(refused, name=name))
        print(say(checked, command=with_home(command)))
    page = status["pages"]["refused"]
    if page:
        refused = "Refused: {count} requests from the website {page}."
        print(say(refused, count=page["count"], page=page["name"]))
        print(
            say("If it is yours: {command}", command=with_home("kt serve tunnel page"))
        )


def _print_machines(side: dict[str, Any]) -> None:
    """The way for computers in other networks and those that were paired."""
    for one in side["openings"]:
        if one["address"]:
            print(
                say("Open for computers in other networks: {url}", url=one["address"])
            )
    for one in side["machines"]:
        now = say("connected" if one["connected"] else "away")
        print(f"  {one['id']}  {one['name']}  ({now})")


__all__ = ["serve_tunnel_cli"]
