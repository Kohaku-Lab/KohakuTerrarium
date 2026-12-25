"""Answer requests from stdin until it closes: ``python -m …computer.macos.hand``."""

import asyncio
import os
import threading
from functools import partial
from pathlib import Path

from kohakuterrarium.computer.behind.hand.driver import Driver
from kohakuterrarium.computer.behind.hand.serving import open_answers, serve
from kohakuterrarium.computer.behind.hand.words import WordReader
from kohakuterrarium.computer.macos.hand.desk import MacDesk
from kohakuterrarium.computer.macos.hand.hand import Hand
from kohakuterrarium.computer.macos.hand.leaving import close_programs
from kohakuterrarium.computer.macos.hand.opening.opener import Opener
from kohakuterrarium.computer.macos.hand.owners import Owners
from kohakuterrarium.computer.macos.hand.scripts import run_script
from kohakuterrarium.computer.macos.hand.system import letters
from kohakuterrarium.computer.macos.hand.system.api import MacApi
from kohakuterrarium.computer.macos.hand.user import (
    FrontGuard,
    UserWatch,
    keep_looking,
)
from kohakuterrarium.computer.macos.hand.view import DeskView
from kohakuterrarium.computer.macos.hand.writing import Writer


async def main() -> None:
    answers = open_answers()
    networks = os.environ.get("KT_READER", "")
    # meant for this process alone, not for what a script starts
    for name in ("PYTHONPATH", "KT_READER"):
        os.environ.pop(name, None)
    api = MacApi()
    driver = await Driver.start()
    stop = threading.Event()
    user = UserWatch(api)
    owners = Owners(api, user)
    desk = MacDesk(api, owners)
    loop = asyncio.get_running_loop()

    def bring(process: int, window: int) -> None:
        values = {"window_id": window} if window else {}
        asked = driver.ask("bring_to_front", pid=process, **values)
        asyncio.run_coroutine_threadsafe(asked, loop)

    hand = Hand(
        desk,
        owners,
        user,
        driver,
        Writer(api, user, driver, letters, stop),
        Opener(api, desk, owners, driver, stop),
        partial(run_script, api, owners),
        WordReader(Path(networks)).lines,
        stop,
    )
    keep_looking(user.look, FrontGuard(api, owners, user, bring).look)
    # apart from the others, as a program may be slow to answer
    keep_looking(owners.look)
    view = DeskView(desk, driver)
    await serve(
        answers, hand.answer, view, partial(close_programs, api, desk, owners), stop
    )


if __name__ == "__main__":
    asyncio.run(main())
