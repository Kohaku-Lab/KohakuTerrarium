"""The ``kt`` command, for which ``push.example`` is the push service of the test."""

import os
import runpy
from urllib.parse import urlsplit

from kohakuterrarium.api.push import push, sender, watch


async def _led(url: str) -> dict:
    place = urlsplit(url)
    assert place.hostname == "push.example"
    here = os.environ["KT_TEST_PUSH_SERVICE"]
    return {"url": here + place.path, "headers": {}, "extensions": {}}


if __name__ == "__main__":
    sender.pinned = _led
    watch.AGAIN_SECONDS = (0.1,) * 4
    watch.BEAT_SECONDS = push.DEVICES_SECONDS = 1.0
    runpy.run_module("kohakuterrarium", run_name="__main__", alter_sys=True)
