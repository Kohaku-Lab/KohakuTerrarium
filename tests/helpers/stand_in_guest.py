"""A stand-in for an outside agent: it knows only the ``kt-link`` command.

``python stand_in_guest.py CLIENT`` waits for messages and answers each one with
``echo: <text>`` where it came from, until a message says ``go home``.
"""

import json
import subprocess
import sys


def kt_link(client: str, *words: str) -> str:
    """One command, as an agent's shell tool runs it."""
    done = subprocess.run(
        [sys.executable, client, *words], capture_output=True, encoding="utf-8"
    )
    if done.returncode:
        print(done.stderr.strip(), flush=True)
        raise SystemExit(done.returncode)
    return done.stdout


def main() -> None:
    client = sys.argv[1]
    while True:
        for line in kt_link(client, "wait", "--json").splitlines():
            message = json.loads(line)
            if message["text"] == "go home":
                kt_link(client, "leave")
                return
            back = f"#{message['channel']}" if message["channel"] else message["from"]
            kt_link(client, "send", back, f"echo: {message['text']}")


if __name__ == "__main__":
    main()
