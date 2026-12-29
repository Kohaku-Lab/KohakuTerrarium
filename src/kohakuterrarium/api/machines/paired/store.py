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


@dataclass(frozen=True)
class FormerName:
    """A name that no paired machine has now. The machine with the pairing ``id`` and its
    ``key`` had it last, with a worker of one of these ``computers``."""

    name: str
    account: int | None
    id: str
    key: str
    computers: list[str] = field(default_factory=list)

    def had_last(self, computer: str | None) -> bool:
        """Whether nobody took the name since, when ``computer`` had it last: empty where
        that is not known, None when nobody ever came under the name."""
        if computer is None:
            return bool(self.computers)
        return not computer or computer in self.computers


class MachineStore:
    """Every paired machine of one config folder, shared by its servers."""

    def __init__(
        self,
        path: Path,
        clock: Callable[[], float] = time.time,
        main_account: Callable[[], int | None] = lambda: None,
    ) -> None:
        self._file = SharedFile(path)
        self._clock = clock
        # Whose the machines from before there were accounts are.
        self._main_account = main_account
        self._machines: dict[str, Machine] = {}
        self._former: list[FormerName] = []

    def all(self) -> list[Machine]:
        """The paired machines, oldest first."""
        self._load()
        return list(self._machines.values())

    def of_account(self, account: int | None) -> tuple[list[Machine], list[FormerName]]:
        """The machines of an account, and the names that machines of it had."""
        self._load()
        whose = self._whose(account)

        def is_mine(one: Machine | FormerName) -> bool:
            return whose(one.account) == whose(account)

        mine = list(filter(is_mine, self._machines.values()))
        return mine, list(filter(is_mine, self._former))

    def with_name(self, name: str) -> tuple[list[Machine], list[FormerName]]:
        """Whoever has or had a name, in any account."""
        self._load()
        paired = [one for one in self._machines.values() if one.name == name]
        return paired, [one for one in self._former if one.name == name]

    def _whose(self, *accounts: int | None) -> Callable[[int | None], int | None]:
        """Gives the first administrator and none the same sign: both have one laboratory."""
        rows = (one.account for one in [*self._machines.values(), *self._former])
        numbers = {one for one in (*accounts, *rows) if one is not None}
        main = self._main_account() if numbers else None
        return lambda account: None if account == main else account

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

        ``before`` are the pairings the same computer had here, which end and whose names
        stay its own, and ``computers`` the ids of its workers.
        """
        now, made = self._clock(), []
        whose = self._whose(account)

        def put(machines: dict[str, Machine], former: list[FormerName]) -> None:
            for one in before:
                if one in machines and whose(machines[one].account) == whose(account):
                    former.append(_former(machines.pop(one)))
            mine = [m for m in machines.values() if whose(m.account) == whose(account)]
            names = {one.name for one in mine}
            free = _free_name(name, names | set(taken))
            new_id = secrets.token_hex(8)
            ids = list(computers)
            new = Machine(new_id, free, key, account, address, now, now, ids)
            machines[new_id] = new
            former[:] = [
                replace(one, id=new_id, key=key) if one.id in before else one
                for one in former
            ]
            made.append(new)

        self._change(put)
        return made[0]

    def came(self, machine_id: str, address: str, computer: str) -> None:
        """Note that a machine connected just now: where, and the id of its worker."""

        def note(machines: dict[str, Machine], _former: list[FormerName]) -> None:
            if (known := machines.get(machine_id)) is not None:
                machines[machine_id] = replace(
                    known,
                    address=address,
                    computers=sorted({*known.computers, computer} - {""}),
                    used_at=self._clock(),
                )

        self._change(note)

    def remove(self, machine_id: str) -> Machine | None:
        """Forget a machine, whose key is good for nothing then; None for an unknown one."""
        known = self.get(machine_id)

        def end(machines: dict[str, Machine], former: list[FormerName]) -> None:
            if (gone := machines.pop(machine_id, None)) is not None:
                former.append(_former(gone))

        self._change(end)
        return known

    def remove_account(self, account: int) -> None:
        """Forget every machine of an account that is gone."""

        def end(machines: dict[str, Machine], former: list[FormerName]) -> None:
            for one in [m.id for m in machines.values() if m.account == account]:
                del machines[one]
            former[:] = [one for one in former if one.account != account]

        if any(one.account == account for one in [*self.all(), *self._former]):
            self._change(end)

    def _load(self) -> None:
        try:
            content = self._file.news()
            if content is not None:
                rows = content["machines"] if content else []
                former = [FormerName(**row) for row in content.get("former", ())]
                self._machines = {row["id"]: Machine(**row) for row in rows}
                self._former = former
        except (ValueError, KeyError, TypeError) as exc:
            # Nobody gets in with a list that makes no sense.
            logger.warning("The list of paired machines is damaged", error=str(exc))
            self._machines, self._former = {}, []

    def _change(
        self, edit: Callable[[dict[str, Machine], list[FormerName]], object]
    ) -> None:
        with self._file.changing():
            machines = {machine.id: machine for machine in self.all()}
            former = list(self._former)
            edit(machines, former)
            whose = self._whose(*(m.account for m in [*machines.values(), *former]))
            here = {(whose(m.account), m.name) for m in machines.values()}
            # The last one of a name had it last.
            by_name = {(whose(one.account), one.name): one for one in former}
            kept = [asdict(one) for at, one in by_name.items() if at not in here]
            rows = [asdict(m) for m in machines.values()]
            self._file.write({"machines": rows, "former": kept})
            self._load()


def _former(machine: Machine) -> FormerName:
    one = machine
    return FormerName(one.name, one.account, one.id, one.key, list(one.computers))


def _free_name(name: str, taken: Collection[str]) -> str:
    free, number = name, 1
    while free in taken:
        number += 1
        free = f"{name}-{number}"
    return free


__all__ = ["FormerName", "Machine", "MachineStore"]
