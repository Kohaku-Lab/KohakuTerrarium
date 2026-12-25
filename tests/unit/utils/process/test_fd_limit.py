"""How many files a process may open: raised as far as the system lets it."""

import pytest

from kohakuterrarium.utils.process import fd_limit


class _Resource:
    RLIMIT_NOFILE = 7
    RLIM_INFINITY = -1

    def __init__(self, soft, hard, accepts):
        self.limits, self.accepts, self.asked = (soft, hard), accepts, []

    def getrlimit(self, which):
        return self.limits

    def setrlimit(self, which, limits):
        self.asked.append(limits[0])
        if limits[0] > self.accepts:
            raise ValueError("not allowed to raise maximum limit")
        self.limits = limits


@pytest.mark.parametrize(
    "soft, hard, accepts, options, asked, result",
    [
        # macOS says unlimited and refuses more than 10240
        (256, -1, 10240, {}, [65536, 10240], 10240),
        (1024, 4096, 4096, {}, [4096], 4096),
        (65536, -1, 65536, {}, [], 65536),
        (-1, -1, 0, {}, [], None),
        (256, -1, 0, {}, [65536, 10240, 4096, 1024], 256),
        (8192, -1, 0, {}, [65536, 10240], 8192),
        (256, -1, 100000, {"target": 2048}, [2048], 2048),
    ],
)
def test_the_highest_limit_the_system_takes(
    monkeypatch, soft, hard, accepts, options, asked, result
):
    system = _Resource(soft, hard, accepts)
    monkeypatch.setattr(fd_limit, "resource", system)
    assert fd_limit.raise_fd_limit(**options) == result == fd_limit.soft_fd_limit()
    assert system.asked == asked
    assert system.limits[1] == hard


def test_a_system_without_such_a_limit(monkeypatch):
    monkeypatch.setattr(fd_limit, "resource", None)
    assert fd_limit.raise_fd_limit() is fd_limit.soft_fd_limit() is None
