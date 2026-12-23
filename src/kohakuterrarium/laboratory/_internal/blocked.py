"""The machines whose workers may not join."""

from dataclasses import dataclass

from kohakuterrarium.laboratory.delivery.shelf import ShelfLine


@dataclass
class _Block:
    """One blocked worker: its name, its machine if known, its number on the line."""

    name: str
    machine: str = ""
    number: int | None = None


class BlockedMachines:
    """Blocked workers; after :meth:`keep_on` they are on disk too.

    A block holds for the machine, whatever name its worker has. The name counts
    where the machine of the block or of the worker is not known.
    """

    def __init__(self) -> None:
        self._blocks: list[_Block] = []
        self._line: ShelfLine | None = None

    def names(self) -> set[str]:
        return {block.name for block in self._blocks}

    def keep_on(self, line: ShelfLine) -> None:
        """Keep the blocks on ``line``, and go on with those that are there."""
        new, self._blocks = [one for one in self._blocks if one.number is None], []
        self._line = line
        for one in line.everything():
            name = str(one.message.get("name") or "")
            machine = str(one.message.get("machine") or "")
            self._blocks.append(_Block(name, machine, one.number))
        for block in new:
            self.add(block.name, block.machine)

    def add(self, name: str, machine: str = "") -> None:
        """Block the worker ``name`` of ``machine``."""
        for block in self._blocks:
            if block.name == name and (not machine or block.machine == machine):
                return
        self._take_out(
            [one for one in self._blocks if one.name == name and not one.machine]
        )
        number = None
        if self._line is not None:
            number = self._line.put({"name": name, "machine": machine})
        self._blocks.append(_Block(name, machine, number))

    def remove(self, name: str) -> None:
        """Let the worker ``name`` join again, and every worker of its machine."""
        machines = {one.machine for one in self._blocks if one.name == name} - {""}
        self._take_out(
            [one for one in self._blocks if one.name == name or one.machine in machines]
        )

    def blocks(self, name: str, machine: str = "") -> bool:
        """Whether this worker may not join."""
        if machine and any(one.machine == machine for one in self._blocks):
            return True
        named = [one for one in self._blocks if one.name == name]
        if not any(not one.machine or not machine for one in named):
            return False
        # A block by name alone holds for the machine from now on.
        self.add(name, machine)
        return True

    def _take_out(self, gone: list[_Block]) -> None:
        self._blocks = [one for one in self._blocks if one not in gone]
        for block in gone:
            if block.number is not None and self._line is not None:
                self._line.take_off(block.number)


__all__ = ["BlockedMachines"]
