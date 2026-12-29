"""The ``kt`` command on a computer whose home network is only itself, as is where its
temporary address leads."""

import runpy

from kohakuterrarium.api.remote_access.ways import all as ways
from kohakuterrarium.api.remote_access.ways.home import HomeWay
from tests.helpers.network.kt.tunnel import Way


def reached(folder) -> tuple:
    home = HomeWay(folder, lambda: "127.0.0.1")
    return home, Way("cloudflare_quick", 0, host="localhost")


if __name__ == "__main__":
    ways.all_ways = reached
    runpy.run_module("kohakuterrarium", run_name="__main__", alter_sys=True)
