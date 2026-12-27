"""What an install or an update has to tell besides that it worked."""

from dataclasses import dataclass, field


@dataclass
class Report:
    """``notes`` are finished sentences; ``new_code`` names the packages that were there
    already and have other Python code now; ``libraries`` are those that became newer.
    """

    notes: list[str] = field(default_factory=list)
    new_code: list[str] = field(default_factory=list)
    libraries: list[str] = field(default_factory=list)


__all__ = ["Report"]
