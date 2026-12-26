"""``kt __serve-at-login``: what a login starts, for as long as the server runs."""

import argparse
import time

from kohakuterrarium.cli.serve import serve
from kohakuterrarium.hosting.again import STARTS_ANEW

LOOK_EVERY_SECONDS = 2.0
# How long ``kt serve stop`` may need to take the server's files away after its end.
STOPPED_WITHIN_SECONDS = 5.0


def run_at_login(args: argparse.Namespace) -> int:
    """Start the background server and stay until it ends.

    0: it was stopped, or another one runs already; 1: it failed and is worth a new start;
    ``STARTS_ANEW``: its page asked for one.
    """
    if serve._current_runtime()["alive"]:
        return 0
    if code := serve.serve_start_cli(args):
        return code
    begun = serve._current_runtime()
    while serve._current_runtime()["alive"]:
        time.sleep(LOOK_EVERY_SECONDS)
    ended = serve._current_runtime()
    if ended["pid"] == begun["pid"] and ended["state"].get("anew"):
        return STARTS_ANEW
    deadline = time.monotonic() + STOPPED_WITHIN_SECONDS
    while serve._current_runtime()["pid"] == begun["pid"] != 0:
        if time.monotonic() > deadline:
            return 1
        time.sleep(0.1)
    return 0


__all__ = ["run_at_login"]
