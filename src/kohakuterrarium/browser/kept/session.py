"""A session on the kept browser of an account."""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.browser.driver import PlaywrightDriver
from kohakuterrarium.browser.kept.browser import kept_browser
from kohakuterrarium.browser.kept.driver import KeptDriver
from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.browser.session.assembly import BrowserSession


def kept_session(
    account_dir: str | Path | None,
    may_share: Callable[[], bool],
    options: BrowserOptions,
    **parts: Any,
) -> BrowserSession:
    """As ``BrowserSession``, with its tabs in the browser the whole account shares.

    The tabs close within seconds once ``may_share`` says no.
    """
    alone = PlaywrightDriver()
    driver = KeptDriver(partial(kept_browser, account_dir, alone), alone, may_share)
    return BrowserSession(options, driver=driver, proxy_factory=driver.proxy, **parts)


def sign_in_session(account_dir: str | Path | None) -> BrowserSession:
    """A session of no creature in the shared browser, for the user to sign in with.

    The logins stay when it closes. It never opens on an empty profile instead.
    """
    kept = partial(kept_browser, account_dir, PlaywrightDriver())
    driver = KeptDriver(kept, None, lambda: True)
    return BrowserSession(BrowserOptions(), driver=driver, proxy_factory=driver.proxy)
