"""Stands in for cloudflared and ngrok: takes their arguments and prints what they print.

Whatever address it announces leads to this computer only; nothing leaves it.
``launcher(folder, name)`` makes a program that writes to and is steered by files in
``folder``: ``about.json`` says how it was started, ``lost`` makes it lose its connection,
``again`` makes it connect again, ``end`` ends it, ``refuse`` makes it fail, and ``name``
holds another temporary name.
"""

import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

NAME = "blue-cat-one-two"
NGROK_NAME = "calm-owl.ngrok-free.dev"
TUNNEL_ID = "f28d5968-1e07-4a79-8055-0c7e58f38341"
# The domain the account of the fake login manages.
DOMAIN = "example.com"
LOGIN_PAGE = "https://dash.cloudflare.com/argotunnel?aud=&callback=x"


def launcher(folder: Path, name: str) -> Path:
    """A program called ``name`` that behaves like the real one, kept in ``folder``."""
    programs = folder / "programs"
    programs.mkdir(parents=True, exist_ok=True)
    start = f'"{sys.executable}" "{__file__}" {name} "{folder}"'
    if os.name == "nt":
        path = programs / f"{name}.cmd"
        path.write_text(f"@{start} %*\r\n", encoding="utf-8")
    else:
        path = programs / name
        path.write_text(f'#!/bin/sh\nexec {start} "$@"\n', encoding="utf-8")
        path.chmod(0o755)
    return path


def about(folder: Path) -> dict:
    """How the program was started; waits until it was."""
    until = time.monotonic() + 20
    while True:
        try:
            return json.loads((folder / "about.json").read_text(encoding="utf-8"))
        except (
            FileNotFoundError,
            PermissionError,
        ):  # Windows refuses it while it is put there
            assert time.monotonic() < until
            time.sleep(0.02)


def _say(text: str, **more: str) -> None:
    line = json.dumps({"lvl": "info", "msg": text, **more}) if more else text
    print(line, file=sys.stderr, flush=True)


def _copy(source: socket.socket, target: socket.socket) -> None:
    try:
        while data := source.recv(65536):
            target.sendall(data)
    except OSError:
        pass
    for sock in (source, target):
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


def _accept(server: socket.socket, port: int) -> None:
    while True:
        visitor, _ = server.accept()
        try:
            origin = socket.create_connection(("127.0.0.1", port), 5)
        except OSError:
            visitor.close()
            continue
        for pair in ((visitor, origin), (origin, visitor)):
            threading.Thread(target=_copy, args=pair, daemon=True).start()


def _forward(folder: Path, args: list[str], target: str) -> None:
    port = int(target.rpartition(":")[2])
    server = socket.create_server(("127.0.0.1", 0))
    threading.Thread(target=_accept, args=(server, port), daemon=True).start()
    about = {
        "pid": os.getpid(),
        "args": args,
        "env": sorted(os.environ),
        "port": server.getsockname()[1],
        "target": target,
    }
    (folder / "about.tmp").write_text(json.dumps(about), encoding="utf-8")
    (folder / "about.tmp").replace(folder / "about.json")


def _stay(folder: Path, again, lost) -> None:
    while not (folder / "end").exists():
        time.sleep(0.02)
        for name, happens in (("lost", lost), ("again", again)):
            try:
                (folder / name).unlink()
            except (FileNotFoundError, PermissionError):
                # Not there, or on Windows still held by whoever makes it.
                continue
            happens()


def _after(args: list[str], option: str) -> str:
    return args[args.index(option) + 1]


def cloudflared(folder: Path, args: list[str]) -> None:
    def connected() -> None:
        _say("INF Registered tunnel connection connIndex=0 event=0 protocol=quic")

    def lost() -> None:
        _say('ERR Serve tunnel error error="no recent network activity" connIndex=0')

    config = json.loads(Path(_after(args, "--config")).read_text(encoding="utf-8"))
    refused = (folder / "refuse").exists()
    if "login" in args:
        _say(f"A browser window should have opened at:\n\n{LOGIN_PAGE}\n")
        while not (folder / "logged_in").exists() and not refused:
            time.sleep(0.02)
        if not refused:
            certificate = folder / "home" / ".cloudflared" / "cert.pem"
            certificate.parent.mkdir(parents=True, exist_ok=True)
            certificate.write_text("certificate", encoding="utf-8")
    elif "create" in args:
        assert Path(_after(args, "--origincert")).is_file()
        if refused:
            _say("failed to create tunnel: Create Tunnel API call failed")
            raise SystemExit(1)
        with (folder / "made").open("a", encoding="utf-8") as made:
            made.write(args[-1] + "\n")
        secret = json.dumps({"TunnelID": TUNNEL_ID, "TunnelSecret": "s"})
        Path(_after(args, "--credentials-file")).write_text(secret, encoding="utf-8")
    elif "route" in args:
        assert args[-2] == TUNNEL_ID
        if refused:
            _say(
                "Failed to add route: dial tcp: lookup api.cloudflare.com: no such host"
            )
            raise SystemExit(1)
        host = args[-1]
        if host.startswith("taken."):
            _say("An A, AAAA, or CNAME record with that host already exists.")
            raise SystemExit(1)
        made = (folder / "made").read_text(encoding="utf-8").split()
        if host.startswith("gone.") and len(made) == 1:
            _say("Failed to add route: tunnel not found")
            raise SystemExit(1)
        routes = folder / "routes"
        known = routes.read_text(encoding="utf-8").split() if routes.exists() else []
        if f"{host}={len(made)}" in known:
            _say(f"INF {host} is already configured to route to your tunnel")
            return
        if any(route.startswith(f"{host}=") for route in known):
            _say("An A, AAAA, or CNAME record with that host already exists.")
            raise SystemExit(1)
        with routes.open("a", encoding="utf-8") as file:
            file.write(f"{host}={len(made)}\n")
        host = host if host.endswith("." + DOMAIN) else f"{host}.{DOMAIN}"
        _say(f"INF Added CNAME {host} which will route to this tunnel tunnelID=x")
    elif refused:
        _say('failed to request quick Tunnel: Post "https://api.trycloudflare.com/x"')
        raise SystemExit(1)
    elif "run" in args:
        assert config["ingress"][-1] == {"service": "http_status:404"}
        _forward(folder, args, config["ingress"][0]["service"])
        connected()
        _stay(folder, connected, lost)
    else:
        assert config == {}
        _forward(folder, args, _after(args, "--url"))
        _say("INF Requesting new quick Tunnel on trycloudflare.com...")
        named = folder / "name"
        name = named.read_text(encoding="utf-8") if named.exists() else NAME
        _say(f"INF |  https://{name}.trycloudflare.com  |")
        connected()
        _stay(folder, connected, lost)


def ngrok(folder: Path, args: list[str]) -> None:
    agent = json.loads(Path(_after(args, "--config")).read_text(encoding="utf-8"))[
        "agent"
    ]
    assert agent["web_addr"] is False and agent["remote_management"] is False
    key = agent["authtoken"]
    if key.startswith("wrong"):
        words = f"authentication failed: Your authtoken: {key}\nERR_NGROK_105"
        _say("failed to auth", err=words)
        raise SystemExit(1)
    if (folder / "refuse").exists():
        _say("failed to start tunnel", err="already online\nERR_NGROK_334")
        raise SystemExit(1)
    _forward(folder, args, args[1])
    url = _after(args, "--url") if "--url" in args else f"https://{NGROK_NAME}"
    _say("tunnel session started", obj="tunnels.session")
    _say("started tunnel", obj="tunnels", url=url)
    session = {"obj": "tunnels.session"}
    _stay(
        folder,
        lambda: _say("client session established", **session),
        lambda: _say("session closed, starting reconnect loop", **session),
    )


if __name__ == "__main__":
    {"cloudflared": cloudflared, "ngrok": ngrok}[sys.argv[1]](
        Path(sys.argv[2]), sys.argv[3:]
    )
