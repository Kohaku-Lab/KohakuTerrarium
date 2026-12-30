"""The copies of projects that buds worked in, when the whole folder of KT goes."""

from pathlib import Path

from kohakuterrarium.terrarium.budding.copies import PLACE, Copy, copies_in
from kohakuterrarium.terrarium.budding.folder import holds_work, tidy


def _places(data: Path) -> list[Path]:
    """Where the copies are, those of each account too."""
    return [data / PLACE, *data.glob(f"users/*/{PLACE}")]


def copies_with_work(data: Path) -> list[Copy]:
    """Those that hold work that is nowhere else."""
    found = [one for place in _places(data) for one in copies_in(place, [])]
    return [one for one in found if holds_work(one.own)]


def take_back(data: Path) -> list[Copy]:
    """Remove the others from their projects, with their branches; returns what stays."""
    found = [one for place in _places(data) for one in copies_in(place, [])]
    return [one for one in found if not tidy(one.own)]


__all__ = ["copies_with_work", "take_back"]
