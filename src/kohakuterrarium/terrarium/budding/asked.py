"""How somebody asks for a bud."""

from dataclasses import dataclass

OWN, SAME = "own", "same"


@dataclass(frozen=True)
class BudAsked:
    """How a bud shall be; everything may be left out.

    It begins behind ``turn`` (in its version ``branch``), else with all there is.
    ``folder`` is ``own`` for a copy of the Git project, ``same`` for the folder of the
    original, or empty for the first where there can be one. ``task`` is said to the bud,
    ``word`` to the original. ``taken`` are names of its team on other machines.
    """

    name: str = ""
    turn: int | None = None
    branch: int | None = None
    folder: str = ""
    task: str = ""
    word: str = ""
    taken: tuple[str, ...] = ()


__all__ = ["OWN", "SAME", "BudAsked"]
