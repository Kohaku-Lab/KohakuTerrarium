"""Sessions while the kept browser shows a window: none of their tabs in it, all logins."""

from pathlib import Path

import pytest

from kohakuterrarium.browser.driver.launch import LaunchPlan
from kohakuterrarium.browser.kept import browser as kept_module
from kohakuterrarium.browser.kept.beside import SameLogins
from kohakuterrarium.browser.kept.browser import KeptBrowser
from tests.helpers.browser.driver import ScriptedBrowser, ScriptedDriver
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

PLAN = LaunchPlan((), True, (), "", (800, 600))
LATER = 4_000_000_000.0


class Chrome:
    """A computer with one browser."""

    def usable(self) -> list[str]:
        return ["chrome"]

    def path_of(self, name: str) -> Path:
        return Path(name)


class Tabs:
    """A session that only takes part."""

    def __getattr__(self, name: str):
        return lambda *args: None


def sign_in(browser: ScriptedBrowser, name: str, value: str = "yes") -> None:
    browser.jar[name] = {
        "name": name,
        "value": value,
        "domain": "site.test",
        "path": "/",
        "expires": LATER,
    }


async def test_a_session_never_works_in_a_browser_with_windows(tmp_path, monkeypatch):
    """A window is open → a session gets a browser without one, with the logins →
    a login in either reaches the other → the window closes and the session goes on →
    what it signs in to then is there for the next one."""
    monkeypatch.setattr(kept_module, "EVEN_OUT_S", 0.01)
    driver = ScriptedDriver(
        lambda browser: sign_in(browser, f"b{len(driver.browsers)}")
    )
    kept = KeptBrowser(tmp_path / "kept", driver, Chrome())
    window = await kept.open_window()
    shown = driver.browser
    lease, _ = await kept.lease(PLAN, Tabs())
    beside = driver.browser
    assert (shown.plan.headless, beside.plan.headless) == (False, True)
    assert len(shown.pages()) == 1 and beside.plan.profile_dir is None
    assert "b1" in beside.jar

    sign_in(shown, "in the window")
    await wait_until(lambda: "in the window" in beside.jar, what="the window's login")
    sign_in(beside, "by the creature")
    await wait_until(lambda: "by the creature" in shown.jar, what="the creature's")

    await window.close()
    assert not shown.alive and lease.is_connected()
    second, _ = await kept.lease(PLAN, Tabs())
    assert len(driver.browsers) == 2
    sign_in(beside, "after the window")
    await second.close_context()
    await lease.close_context()
    assert not driver.alive()
    saved = driver.browser
    assert saved.plan.headless and saved.plan.profile_dir
    assert {"in the window", "by the creature", "after the window"} <= saved.jar.keys()


@pytest.mark.parametrize(
    ("anew", "beside_after", "expected"),
    [
        pytest.param({"a": "1"}, {"a": "1"}, {"a": "1"}, id="nothing-changed"),
        pytest.param({}, {"a": "1"}, {"a": "1"}, id="forgotten-by-ending"),
        pytest.param({"a": "1"}, {"a": "2"}, {"a": "2"}, id="newer-beside"),
        pytest.param({"a": "1"}, {}, {}, id="signed-out-beside"),
        pytest.param(
            {"a": "1", "gone": "1"}, {"a": "1"}, {"a": "1"}, id="signed-out-before"
        ),
        pytest.param(
            {"a": "1", "b": "1"}, {"a": "1"}, {"a": "1", "b": "1"}, id="new-in-a-window"
        ),
    ],
)
async def test_a_browser_that_starts_again_loses_no_login(anew, beside_after, expected):
    """What the kept browser has ``anew``, and one beside ``beside_after`` meanwhile."""

    def browser(jar: dict[str, str]) -> ScriptedBrowser:
        made = ScriptedBrowser(ScriptedDriver(), PLAN, Tabs())
        for name, value in jar.items():
            sign_in(made, name, value)
        return made

    kept, beside = browser({"a": "1", "gone": "1"}), browser({})
    logins = SameLogins(beside)
    await logins.begin(kept)
    del beside.jar["gone"]
    await logins.even_out(kept)
    assert kept.jar.keys() == {"a"}

    beside.jar = browser(beside_after).jar
    kept = browser(anew)
    await logins.catch_up(kept)
    for one in (kept, beside):
        assert {name: cookie["value"] for name, cookie in one.jar.items()} == expected
