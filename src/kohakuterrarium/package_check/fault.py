"""One thing that is wrong, and the list of them."""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Fault:
    """``text`` about ``line`` of ``file``. A ``minor`` one does not keep the package
    from working."""

    file: Path
    line: int
    text: str
    minor: bool = False


@dataclass
class Faults:
    """What was found so far, each thing once."""

    found: list[Fault] = field(default_factory=list)

    def add(self, file: Path, line: int, text: str, *, minor: bool = False) -> None:
        """Add a fault, unless it only repeats the cause of one that is told already."""
        if not any(one.text in text and (minor or not one.minor) for one in self.found):
            self.found.append(Fault(file, line, text, minor))

    def in_order(self) -> list[Fault]:
        """File after file as they were looked at, each from top to bottom."""
        files = list(dict.fromkeys(one.file for one in self.found))
        return sorted(self.found, key=lambda one: (files.index(one.file), one.line))


__all__ = ["Fault", "Faults"]
