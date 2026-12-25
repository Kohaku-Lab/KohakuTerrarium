"""How a tool reaches the computers of its creature.

The ``computer`` plugin publishes a :class:`ComputerAccess` under
``runtime_services[COMPUTER_SERVICE]``.
"""

from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from kohakuterrarium.computer.session import ComputerSession

COMPUTER_SERVICE = "computer"


@runtime_checkable
class ComputerAccess(Protocol):
    """The places of one creature, and its session in each."""

    # Whether the model takes pictures; without them it gets the words on the screen.
    sees: bool

    def places(self) -> tuple[str, ...]:
        """The ids of the places chosen for this creature."""
        ...

    def session(self, place: str = "", programs: Any = None) -> "ComputerSession":
        """The session in ``place``, the first chosen one when empty.

        ``programs`` is the ``subprocess_runner`` of the call, whose rules hold for the
        programs there; without one it is that of the creature.

        Raises a ``ComputerError`` when the creature may not work there.
        """
        ...


def computer_access(context: Any) -> ComputerAccess | None:
    """The access published for the call behind ``context``; ``None`` without one."""
    services = getattr(context, "runtime_services", None) or {}
    access = services.get(COMPUTER_SERVICE)
    return access if isinstance(access, ComputerAccess) else None
