"""One browser per persistent profile: two on one folder corrupt it."""

import asyncio

import pytest

from kohakuterrarium.browser.driver import profiles
from kohakuterrarium.browser.driver.profiles import claim_profile
from kohakuterrarium.browser.errors import BrowserUnavailableError


class Process:
    """A launched browser as the claim sees it: running until ``running`` is false."""

    running = True

    def exited(self) -> bool:
        return not self.running


@pytest.fixture(autouse=True)
def short_wait(monkeypatch):
    monkeypatch.setattr(profiles, "RELEASE_WAIT_S", 0.1)
    monkeypatch.setattr(profiles, "POLL_S", 0.01)


@pytest.fixture
def path(tmp_path):
    (tmp_path / "p").mkdir()
    return str(tmp_path / "p")


async def held(path) -> tuple[profiles.ProfileClaim, Process]:
    claim, browser = await claim_profile(path), Process()
    claim.held_by(browser)
    return claim, browser


async def test_a_running_browser_keeps_its_profile_under_every_spelling(path, tmp_path):
    claim, browser = await held(path)
    profiles.forget_if_released(claim)
    for spelling in (path, str(tmp_path / "p" / ".." / "p")):
        with pytest.raises(BrowserUnavailableError, match="could not be confirmed"):
            await claim_profile(spelling)
    (await claim_profile(str(tmp_path / "q"))).drop()
    browser.running = False
    (await claim_profile(path)).drop()


async def test_a_browser_that_exits_while_waited_for_frees_the_profile(
    path, monkeypatch
):
    monkeypatch.setattr(profiles, "RELEASE_WAIT_S", 30)
    _, browser = await held(path)
    waiting = asyncio.create_task(claim_profile(path))
    await asyncio.sleep(0.03)
    assert not waiting.done()
    browser.running = False
    (await asyncio.wait_for(waiting, 10)).drop()


async def test_a_launch_in_progress_holds_the_profile_until_it_is_dropped(path):
    pending = await claim_profile(path)
    with pytest.raises(BrowserUnavailableError):
        await claim_profile(path)
    pending.drop()
    (await claim_profile(path)).drop()
