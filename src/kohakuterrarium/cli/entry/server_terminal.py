"""What ``kt web`` says in a terminal, in the language of the user."""

import kohakuterrarium.cli.words.serving.serve as sentences
from kohakuterrarium.cli.words import say, told
from kohakuterrarium.utils.logging import current_log_path


class ServerTerminal:
    """Says where the page is, how the server ends and where its log is."""

    def listening(self, url: str, notes: list[str]) -> None:
        print(say("KT is open at {url}", url=url), flush=True)
        for note in notes:
            print(f"  {told(note, sentences.WORDS, say)}", flush=True)
        print(f"  {say('Ctrl+C ends it.')}", flush=True)
        if path := current_log_path():
            print(f"  {say('log')}: {path}", flush=True)

    def ending(self) -> None:
        print(say("KT saves the sessions and ends…"), flush=True)


__all__ = ["ServerTerminal"]
