"""Answers of inline commands that the model has not read yet."""

from kohakuterrarium.parsing import CommandResultEvent


class CommandAnswers:
    """The command answers of one turn, each owed to the model once.

    An answer stands in the model's own last message, so it reads it only with
    another request, unless it went on speaking behind it.
    """

    def __init__(self) -> None:
        self._given: set[tuple[str, str]] = set()
        self._unread: list[str] = []

    def heard(self, event: CommandResultEvent) -> None:
        """Note an answer for the model to read, unless this turn gave it before."""
        answer = (event.command, event.content or event.error or "")
        if answer[1] and answer not in self._given:
            self._given.add(answer)
            self._unread.append(event.command)

    def spoke(self, text: str) -> None:
        """The model wrote ``text`` behind the answers."""
        if text.strip():
            self._unread.clear()

    def take(self) -> str:
        """What tells the model to read them; empty when there is nothing to read."""
        names = ", ".join(dict.fromkeys(self._unread))
        self._unread.clear()
        return (
            f"[{names}: the result is in your last message, after the command.]"
            if names
            else ""
        )


__all__ = ["CommandAnswers"]
