"""The way back: places left behind, so esc returns to exactly where the user was."""

from dataclasses import dataclass

CHAT = "chat"
MAIN = "main"
SIDE = "side"
# an entry of a list page, read by itself
DETAIL = "detail"


@dataclass(frozen=True)
class Place:
    """Where the user is over the conversation: a page, the area of it with the keys, and the
    item that area shows. Opening another conversation empties the stack, so a place does not
    need to name one."""

    page: str = CHAT
    area: str = MAIN
    item: str = ""


BASE = Place()


class Stack:
    """The places esc goes back through. Moves are told where the user is (``here``), so the
    stack never holds a second copy of that."""

    def __init__(self) -> None:
        self._places: list[Place] = []

    def __len__(self) -> int:
        return len(self._places)

    def page(self, here: Place, page: str) -> Place:
        """A page key: from the conversation the page opens over it; from another page it takes
        that one's place."""
        if page == CHAT:
            return self.conversation()
        self._places = [here] if here.page == CHAT else self._places[:1] or [BASE]
        return Place(page=page)

    def go(self, here: Place, place: Place) -> Place:
        """A jump the user will want to return from (a detail, the palette)."""
        if place != here:
            self._places.append(here)
        return place

    def conversation(self) -> Place:
        """A conversation opened: that is the base, with nothing to go back to."""
        self._places.clear()
        return BASE

    def back(self, here: Place) -> Place | None:
        """One step back; None at the base."""
        while self._places:
            place = self._places.pop()
            if place != here:
                return place
        return None if here == BASE else BASE
