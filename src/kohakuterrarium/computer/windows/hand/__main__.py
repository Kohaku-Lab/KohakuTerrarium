"""Answer requests from stdin until it closes: ``python -m …computer.windows.hand``."""

import asyncio
import os
import threading
from functools import partial

from kohakuterrarium.computer.behind.hand.driver import Driver
from kohakuterrarium.computer.behind.hand.serving import open_answers, serve
from kohakuterrarium.computer.behind.hand.words import WordReader
from kohakuterrarium.computer.sound.live import Listeners
from kohakuterrarium.computer.sound.takes import Takes
from kohakuterrarium.computer.windows.hand.api import WindowsApi
from kohakuterrarium.computer.windows.hand.desk.arrivals import Arrivals
from kohakuterrarium.computer.windows.hand.desk.desk import WindowsDesk
from kohakuterrarium.computer.windows.hand.desk.documents import Documents
from kohakuterrarium.computer.windows.hand.entrance.entrances import Entrances
from kohakuterrarium.computer.windows.hand.hand import Hand
from kohakuterrarium.computer.windows.hand.programs.leaving import close_programs
from kohakuterrarium.computer.windows.hand.menus import Menus, WindowsMenus
from kohakuterrarium.computer.windows.hand.opening.opener import Opener
from kohakuterrarium.computer.windows.hand.own.keyboard import Keyboard
from kohakuterrarium.computer.windows.hand.own.mouse import Mouse
from kohakuterrarium.computer.windows.hand.own.pointer import BorrowedPointer
from kohakuterrarium.computer.windows.hand.own.pages import ScrolledPages
from kohakuterrarium.computer.windows.hand.own.popups import Popups
from kohakuterrarium.computer.windows.hand.playing import Playing
from kohakuterrarium.computer.windows.hand.prints import Print
from kohakuterrarium.computer.windows.hand.programs.scripts import run_script
from kohakuterrarium.computer.windows.hand.scrolling import Scrolling
from kohakuterrarium.computer.windows.hand.tabs import WindowTabs
from kohakuterrarium.computer.windows.hand.desk.user import (
    FrontGuard,
    UserWatch,
    keep_looking,
)
from kohakuterrarium.computer.windows.hand.view import DeskView
from kohakuterrarium.computer.windows.sound.programs import of_the_programs


async def main() -> None:
    answers = open_answers()
    networks = os.environ.get("KT_READER", "")
    # meant for this process alone, not for what a script starts
    for name in ("__PYVENV_LAUNCHER__", "PYTHONPATH", "KT_READER"):
        os.environ.pop(name, None)
    api = WindowsApi()
    api.bind_children()
    driver = await Driver.start()
    stop = threading.Event()
    pointer = BorrowedPointer(api)
    user = UserWatch(api, is_borrowed=pointer.is_borrowed)
    arrivals = Arrivals(api, untouched_s=user.untouched_s)
    desk = WindowsDesk(api, arrivals, Documents(WindowTabs()))
    read = WordReader(networks).lines
    script = partial(run_script, api)
    entrances = Entrances(api)
    quiet = {"menus": Menus(WindowsMenus()), "scrolling": Scrolling(api)}
    quiet |= {"keyboard": Keyboard(api), "mouse": Mouse(api)}
    quiet |= {"popups": Popups(api), "pages": ScrolledPages(api)}
    quiet |= {"entrances": entrances, "pointer": pointer}
    quiet |= {"opener": Opener(desk, arrivals, entrances, stop)}
    sound = partial(of_the_programs, Playing(api, arrivals), api.parents)
    quiet |= {"takes": Takes(sound)}
    hand = Hand(desk, user, driver, script, stop, arrivals, read, **quiet)
    guard = FrontGuard(api, desk, is_borrowed=pointer.is_borrowed)
    keep_looking(user.look, arrivals.look, guard.look, closely=desk.is_at_work)
    # apart from the others, as a program may be slow to answer
    keep_looking(desk.meet_new)
    view = DeskView(desk, driver, Print, api)
    end = partial(close_programs, api, desk)
    await serve(answers, hand.answer, view, end, stop, Listeners(sound))


if __name__ == "__main__":
    asyncio.run(main())
