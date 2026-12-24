"""A folder of a package that counts as installed for a while."""

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.packages import locations
from kohakuterrarium.packages.walk import list_packages


@contextmanager
def as_installed(name: str, folder: Path) -> Iterator[None]:
    """Let ``@name`` and the parts it lists be found in ``folder`` within the block.

    The packages that are installed stay beside it, and nothing changes in KT's folder.
    It holds for the whole process, so it is for a command and not for a server.
    """
    others = {
        one["name"]: Path(one["path"]) for one in list_packages() if not one["local"]
    }
    before = locations.PACKAGES_DIR, locations.PROJECT_DIR
    project = locations.project_dir()
    with tempfile.TemporaryDirectory(prefix="kt-check-") as home:
        packages = Path(home) / "packages"
        packages.mkdir()
        locations.PACKAGES_DIR, locations.PROJECT_DIR = packages, project
        try:
            for other, root in {**others, name: folder}.items():
                locations.write_link(other, root)
            yield
        finally:
            locations.PACKAGES_DIR, locations.PROJECT_DIR = before


__all__ = ["as_installed"]
