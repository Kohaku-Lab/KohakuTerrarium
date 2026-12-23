"""Stands in for cloudflared: prints what it prints, and forwards to the given port.

The address it announces is this computer's own; nothing leaves it. Run as a program:
``fake_cloudflared.py <folder> tunnel ... --url http://127.0.0.1:<port>``. It leaves its
process id and environment names in ``folder``, connects again when a file ``again``
appears there, and ends by itself when ``end`` does.
"""

import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

NAME = "blue-cat-one-two"


def say(text: str) -> None:
    print(f"2026-12-23T00:00:00Z INF {text}", file=sys.stderr, flush=True)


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


def _forward(server: socket.socket, port: int) -> None:
    while True:
        visitor, _ = server.accept()
        try:
            origin = socket.create_connection(("127.0.0.1", port), 5)
        except OSError:
            visitor.close()
            continue
        for pair in ((visitor, origin), (origin, visitor)):
            threading.Thread(target=_copy, args=pair, daemon=True).start()


def main() -> None:
    folder, args = Path(sys.argv[1]), sys.argv[2:]
    if (folder / "refuse").exists():
        say(
            'failed to request quick Tunnel: Post "https://api.trycloudflare.com/tunnel"'
        )
        raise SystemExit(1)
    port = int(args[args.index("--url") + 1].rpartition(":")[2])
    past = folder / "past_the_entrance"
    if past.exists():
        port = int(past.read_text())
    server = socket.create_server(("127.0.0.1", 0))
    threading.Thread(target=_forward, args=(server, port), daemon=True).start()
    about = {
        "pid": os.getpid(),
        "args": args,
        "env": sorted(os.environ),
        "port": server.getsockname()[1],
    }
    (folder / "about.tmp").write_text(json.dumps(about))
    (folder / "about.tmp").replace(folder / "about.json")
    say("Requesting new quick Tunnel on trycloudflare.com...")
    say(f"|  https://{NAME}.trycloudflare.com  |")
    say("Registered tunnel connection connIndex=0")
    while not (folder / "end").exists():
        time.sleep(0.02)
        if (folder / "again").exists():
            (folder / "again").unlink()
            say("Registered tunnel connection connIndex=0")


if __name__ == "__main__":
    main()
