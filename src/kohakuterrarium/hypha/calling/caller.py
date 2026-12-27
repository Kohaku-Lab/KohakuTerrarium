"""Calls KT from another computer and lends it the hands of this user, until Ctrl+C.

Standard library only: it is sent as a file. ``caller.py URL [NAME]``.
"""

import base64
import hashlib
import os
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid

READY = os.environ.get("KT_READY", "")
# KT lets this computer go; anything else is a line that broke.
LET_GO = 4410
AGAIN_S = 5
GIVE_UP_S = 24 * 3600
QUIET_S = 90


class Refused(Exception):
    pass


def own_mark():
    """What tells this computer and user from another one with the same name."""
    told = ""
    for file in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            with open(file, encoding="utf-8") as kept:
                told = told or kept.read().strip()
        except OSError:
            pass
    told = "kt " + (told or str(uuid.getnode())) + " " + str(os.getuid())
    return hashlib.sha256(told.encode()).hexdigest()[:16]


def opened(url, key, name):
    """A WebSocket to KT, and the key to come back with."""
    parts = urllib.parse.urlsplit(url)
    secure = parts.scheme == "https"
    port = parts.port or (443 if secure else 80)
    line = socket.create_connection((parts.hostname, port), 20)
    if secure:
        context = ssl.create_default_context()
        line = context.wrap_socket(line, server_hostname=parts.hostname)
    nonce = base64.b64encode(os.urandom(16)).decode()
    asked = urllib.parse.urlencode({"name": name, "mark": own_mark()})
    line.sendall(
        (
            f"GET /hand/line?{asked} HTTP/1.1\r\nHost: {parts.netloc}\r\n"
            f"X-KT-Hand: {key}\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {nonce}\r\n\r\n"
        ).encode()
    )
    file = line.makefile("rb")
    first = file.readline(4096).split()
    again = key
    proof = ""
    while True:
        row = file.readline(8192)
        if row in (b"\r\n", b"\n", b""):
            break
        left, _, right = row.decode("latin-1").partition(":")
        if left.strip().lower() == "x-kt-again":
            again = right.strip()
        if left.strip().lower() == "sec-websocket-accept":
            proof = right.strip()
    status = first[1] if len(first) > 1 else b"?"
    if status in (b"401", b"403", b"404"):
        raise Refused
    want = hashlib.sha1((nonce + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode())
    if status != b"101" or proof != base64.b64encode(want.digest()).decode():
        raise OSError("no WebSocket: " + status.decode("latin-1"))
    line.settimeout(QUIET_S)
    return line, file, again


def head(kind, size):
    if size < 126:
        return bytes([0x80 | kind, 0x80 | size])
    if size < 65536:
        return bytes([0x80 | kind, 0xFE]) + struct.pack(">H", size)
    return bytes([0x80 | kind, 0xFF]) + struct.pack(">Q", size)


def carried(line, file):
    """Join the line with a hand until one of them ends; the code KT closed it with."""
    guard = threading.Lock()

    def send(kind, data):
        mask = os.urandom(4)
        size = len(data)
        key = int.from_bytes((mask * (size // 4 + 1))[:size], "big")
        mixed = (int.from_bytes(data, "big") ^ key).to_bytes(size, "big")
        with guard:
            line.sendall(head(kind, size) + mask + mixed)

    hand = subprocess.Popen(
        [sys.executable, "-I", "-B", "-c", READY],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )

    def up():
        try:
            while True:
                data = hand.stdout.read1(65536)
                if not data:
                    break
                send(2, data)
            line.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    threading.Thread(target=up, daemon=True).start()
    code = 0
    try:
        while True:
            start = file.read(2)
            if len(start) < 2:
                break
            kind, size = start[0] & 15, start[1] & 127
            if size > 125:
                wide = 2 if size == 126 else 8
                size = int.from_bytes(file.read(wide), "big")
            data = file.read(size)
            if len(data) < size:
                break
            if kind == 8:
                code = int.from_bytes(data[:2], "big")
                break
            if kind == 9:
                send(10, data)
            elif kind < 3:
                hand.stdin.write(data)
                hand.stdin.flush()
    except OSError:
        pass
    try:
        hand.stdin.close()
    except OSError:
        pass
    try:
        hand.wait(20)
    except subprocess.TimeoutExpired:
        hand.kill()
    line.close()
    return code


def main():
    url = sys.argv[1]
    name = sys.argv[2] if len(sys.argv) > 2 else socket.gethostname()
    base, _, key = url.rpartition("/hand/")
    where = urllib.parse.urlsplit(base).netloc
    seen, told = time.monotonic(), False
    while time.monotonic() - seen < GIVE_UP_S:
        try:
            line, file, key = opened(base, key, name)
        except Refused:
            print("KT does not take this line any more. Copy a new one from KT.")
            return 1
        except (OSError, ValueError) as error:
            if not told:
                print(
                    f"{where} does not answer ({error}). Trying again ...", flush=True
                )
            told = True
            time.sleep(AGAIN_S)
            continue
        said = " again" if told else ""
        print(
            f"Connected to {where}{said}. Creatures there can work here now. "
            "Ctrl+C ends it.",
            flush=True,
        )
        seen, told = time.monotonic(), True
        if carried(line, file) == LET_GO:
            print("KT let this computer go.")
            return 0
        print(f"The connection to {where} broke. Trying again ...", flush=True)
        seen = time.monotonic()
        time.sleep(1)
    print("KT did not come back.")
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nEnded. No creature works here any more.")
