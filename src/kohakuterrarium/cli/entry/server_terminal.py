"""What ``kt web`` says in a terminal, in the language of the user."""

import time
from typing import Any

import kohakuterrarium.cli.words.serving.serve as sentences
from kohakuterrarium.cli.words import say, told
from kohakuterrarium.hosting.stopped_words import (
    HANGS,
    RESTARTING,
    STANDS,
    STANDS_UNTIL,
)
from kohakuterrarium.utils.logging import current_log_path


class ServerTerminal:
    """Says where the page is, how the server ends, where its log is, and what holds up
    the creatures."""

    def __init__(self) -> None:
        self._url = ""

    def listening(self, url: str, notes: list[str]) -> None:
        self._url = url
        print(say("KT is open at {url}", url=url), flush=True)
        for note in notes:
            print(f"  {told(note, sentences.WORDS, say)}", flush=True)
        print(f"  {say('Ctrl+C ends it.')}", flush=True)
        if path := current_log_path():
            print(f"  {say('log')}: {path}", flush=True)

    def creatures(self, news: str, status: Any, whose: str) -> None:
        match news:
            case "hangs":
                said = say(HANGS, time=_clock_time(status.since))
            case "stopped" if status.next_try is not None:
                said = say(STANDS_UNTIL, time=_clock_time(status.next_try))
            case "stopped":
                said = say(STANDS)
            case "restarting":
                said = say(RESTARTING)
            case _:
                said = say("The creatures answer again.")
        print(f"{whose}: {said}" if whose else said, flush=True)
        if news in ("hangs", "stopped") and not whose:
            print(
                f"  {say('Restart them on the page: {url}', url=self._url)}", flush=True
            )

    def ending(self) -> None:
        print(say("KT saves the sessions and ends…"), flush=True)


def _clock_time(at: float) -> str:
    return time.strftime("%H:%M", time.localtime(at))


__all__ = ["ServerTerminal"]
