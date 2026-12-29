"""The paired machines, kept in the config folder.

The file holds the public half of each key, so nobody comes in with what stands there.
Methods read and write a small file and block.
"""

import secrets
import time
from collections.abc import Callable, Collection
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from kohakuterrarium.api.remote_access.shared_file import SharedFile
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class Machine:
    """One paired machine. ``account`` is the one that let it in, None without accounts;
    ``address`` is where it came in last, ``computers`` the ids of the workers of its computer.
    """

    id: str
    name: str
    key: str
    account: int | None
    address: str
    added_at: float
    used_at: float
    computers: list[str] = field(default_factory=list)


class MachineStore:
    """Every paired machine of one config folder, shared by its servers."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self._file = SharedFile(path)
        self._clock = clock
        self._machines: dict[str, Machine] = {}

    def all(self) -> list[Machine]:
        """The paired machines, oldest first."""
        self._load()
        return list(self._machines.values())

    def ids(self) -> set[str]:
        return {machine.id for machine in self.all()}

    def get(self, machine_id: str) -> Machine | None:
        """The machine with this pairing; None when it was removed."""
        return next((m for m in self.all() if m.id == machine_id), None)

    def add(
        self,
        name: str,
        key: str,
        account: int | None,
        address: str,
        *,
        taken: Collection[str] = (),
        before: Collection[str] = (),
        computers: Collection[str] = (),
    ) -> Machine:
        """Pair a machine; its name gets a number when it is ``taken`` in the account.

        ``before`` are the pairings the same computer had here, which end, and
        ``computers`` the ids of its workers.
        """
        now, made = self._clock(), []

        def put(machines: dict[str, Machine]) -> None:
            for one in before:
                if one in machines and machines[one].account == account:
                    del machines[one]
            names = {m.name for m in machines.values() if m.account == account}
            free = _free_name(name, names | set(taken))
            new_id = secrets.token_hex(8)
            ids = list(computers)
            machines[new_id] = Machine(
                new_id, free, key, account, address, now, now, ids
            )
            made.append(machines[new_id])

        self._change(put)
        return made[0]

    def came(self, machine_id: str, name: str, address: str, computer: str) -> None:
        """Note that a machine connected just now: its name, where, and its id."""

        def note(machines: dict[str, Machine]) -> None:
            if (known := machines.get(machine_id)) is not None:
                machines[machine_id] = replace(
                    known,
                    name=name,
                    address=address,
                    computers=sorted({*known.computers, computer} - {""}),
                    used_at=self._clock(),
                )

        self._change(note)

    def remove(self, machine_id: str) -> Machine | None:
        """Forget a machine, whose key is good for nothing then; None for an unknown one."""
        known = self.get(machine_id)
        self._change(lambda machines: machines.pop(machine_id, None))
        return known

    def remove_account(self, account: int) -> None:
        """Forget every machine of an account that is gone."""
        gone = [m.id for m in self.all() if m.account == account]
        if gone:
            self._change(lambda machines: [machines.pop(one, None) for one in gone])

    def _load(self) -> None:
        try:
            content = self._file.news()
            if content is not None:
                rows = content["machines"] if content else []
                self._machines = {row["id"]: Machine(**row) for row in rows}
        except (ValueError, KeyError, TypeError) as exc:
            # Nobody gets in with a list that makes no sense.
            logger.warning("The list of paired machines is damaged", error=str(exc))
            self._machines = {}

    def _change(self, edit: Callable[[dict[str, Machine]], object]) -> None:
        with self._file.changing():
            machines = {machine.id: machine for machine in self.all()}
            edit(machines)
            self._file.write({"machines": [asdict(m) for m in machines.values()]})
            self._load()


def _free_name(name: str, taken: Collection[str]) -> str:
    free, number = name, 1
    while free in taken:
        number += 1
        free = f"{name}-{number}"
    return free


__all__ = ["Machine", "MachineStore"]
