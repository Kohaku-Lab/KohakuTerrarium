"""The names of the workers that may not join."""

from kohakuterrarium.laboratory.delivery.shelf import ShelfLine


class BlockedNames:
    """Blocked worker names; after :meth:`keep_on` they are on disk too."""

    def __init__(self) -> None:
        # Each name and its number on the line.
        self._names: dict[str, int | None] = {}
        self._line: ShelfLine | None = None

    def __contains__(self, name: str) -> bool:
        return name in self._names

    def names(self) -> set[str]:
        return set(self._names)

    def keep_on(self, line: ShelfLine) -> None:
        """Keep the names on ``line``, and go on with those of the process before."""
        new = [name for name, number in self._names.items() if number is None]
        self._line = line
        for one in line.everything():
            self._names[str(one.message.get("name") or "")] = one.number
        for name in new:
            self.add(name)

    def add(self, name: str) -> None:
        if self._names.get(name) is None:
            message = {"name": name}
            self._names[name] = self._line.put(message) if self._line else None

    def remove(self, name: str) -> None:
        number = self._names.pop(name, None)
        if number is not None and self._line is not None:
            self._line.take_off(number)


__all__ = ["BlockedNames"]
