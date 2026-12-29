"""What KT installs for the user: it belongs to KT and not to the screen that asked."""

import asyncio
import threading

import pytest

from kohakuterrarium.studio.setup import installs, programs, start
from kohakuterrarium.utils.config_dir import config_dir


@pytest.fixture
def market(monkeypatch):
    """Packages that arrive when ``market.may_come`` says so, and fail with ``fault``."""

    class Market:
        asked: list[str] = []
        fault: Exception | None = None
        may_come = threading.Event()

    market = Market()
    market.asked, market.may_come = [], threading.Event()

    def ensure(spec):
        market.asked.append(spec)
        assert market.may_come.wait(30)
        if market.fault:
            raise market.fault
        name = spec.lstrip("@")
        (config_dir() / "packages" / name).mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(programs, "ensure", ensure)
    monkeypatch.setattr(start, "ensure", ensure)
    monkeypatch.setattr(programs, "package_backend", lambda _name: object())
    monkeypatch.setattr(programs, "bound_backend", lambda _name: object())
    monkeypatch.setattr(programs.shutil, "which", lambda _name: None)
    return market


def _states() -> dict[str, str]:
    return {row["id"]: row["state"] for row in installs.rows("en")}


async def _until(holds) -> None:
    async with asyncio.timeout(30):
        while not holds():
            await asyncio.sleep(0.005)


async def test_what_was_asked_for_goes_on_beside_each_other_and_after_a_restart(market):
    screen = asyncio.create_task(installs.bring("agy"))
    await _until(lambda: market.asked)
    screen.cancel()
    await asyncio.gather(screen, return_exceptions=True)
    await installs.begin("agy")
    await installs.begin(installs.STARTER)
    # Neither waits for the other, nor does the first begin twice.
    await _until(lambda: sorted(market.asked) == ["@kt-agy", "@kt-biome"])
    assert _states() == {"agy": "installing", "kt-biome": "installing"}
    assert {one.name for one in installs.running()} == {
        "Google Antigravity",
        "kt-biome",
    }

    await installs.close()
    market.may_come.set()
    assert not installs.is_at_work()
    await installs.go_on()
    # What needs nothing after it is told no more; a program waits to be connected.
    await _until(lambda: _states() == {"agy": "ready"})
    await installs.finish("agy")
    assert _states() == {}
    await installs.close()


async def test_a_failure_stays_readable_until_it_is_tried_again_or_stopped(market):
    market.may_come.set()
    market.fault = RuntimeError("no network here")
    await installs.begin("claude-code")
    await _until(lambda: _states() == {"claude-code": "failed"})
    [row] = installs.rows("en")
    assert "no network here" in row["problem"]["detail"]
    market.fault = None
    await installs.begin("claude-code")
    await _until(lambda: _states() == {"claude-code": "ready"})

    market.may_come.clear()
    await installs.begin(installs.STARTER)
    installs.hide(installs.STARTER)
    assert [row["hidden"] for row in installs.rows("en")] == [False, True]
    await installs.stop(installs.STARTER)
    assert _states() == {"claude-code": "ready"}
    await installs.close()
    market.may_come.set()
    await installs.go_on()
    assert not installs.is_at_work(), "what was stopped stays stopped"
    await installs.close()
