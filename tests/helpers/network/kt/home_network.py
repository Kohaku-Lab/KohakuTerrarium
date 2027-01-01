"""The ``kt`` command on a computer whose home network is only itself, as is where its
temporary address leads."""

import os
import runpy

from kohakuterrarium.api.remote_access.ways import all as ways
from kohakuterrarium.api.remote_access.ways import home
from tests.helpers.network.kt.tunnel import Way
from tests.helpers.network.ports import free_port

PORT = "KT_TEST_HOME_PORT"


def at_home(kt) -> None:
    """Gives ``kt`` that command, and its address at home a port no other test gets."""
    kt.command = "tests.helpers.network.kt.home_network"
    kt.env[PORT] = str(free_port())


def reached(folder) -> tuple:
    at_home_way = home.HomeWay(folder, lambda: "127.0.0.1")
    return at_home_way, Way("cloudflare_quick", 0, host="localhost")


if __name__ == "__main__":
    ways.all_ways = reached
    home.FIRST_PORT = int(os.environ[PORT])
    runpy.run_module("kohakuterrarium", run_name="__main__", alter_sys=True)
