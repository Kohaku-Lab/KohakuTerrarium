"""The ``kt`` command on a computer whose home network is only itself."""

import runpy

from kohakuterrarium.api.remote_access.ways.home import HomeWay

if __name__ == "__main__":
    _, *rest = HomeWay.__init__.__defaults__
    HomeWay.__init__.__defaults__ = (lambda: "127.0.0.1", *rest)
    runpy.run_module("kohakuterrarium", run_name="__main__", alter_sys=True)
