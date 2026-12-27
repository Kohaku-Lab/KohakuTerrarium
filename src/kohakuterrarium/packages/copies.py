"""The files of a repository at one version: by git, or the copy at KT's own address.

The copies are those of the versions in the marketplace, by repository and by the commit or
tag its list names. What a copy has to be stands in the list beside the copies.
"""

import shutil
import tempfile
from pathlib import Path

from kohakuterrarium.launcher import settings
from kohakuterrarium.launcher.downloader import DownloadError, download_to
from kohakuterrarium.launcher.outside.chosen import CHINA, OFFICIAL
from kohakuterrarium.launcher.outside.ways.remembered import good_way, remember
from kohakuterrarium.launcher.outside.ways.table import OURS, host_of
from kohakuterrarium.packages import git_backend
from kohakuterrarium.packages.manifest import _force_rmtree
from kohakuterrarium.packages.sources import unpacked
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.clients import client

httpx = deferred_module("httpx")
logger = get_logger(__name__)

COPIES = f"{OURS}packages/"
_GITHUB = "https://github.com/"


def bring(url: str, target: Path, ref: str | None) -> None:
    """Put the repository ``url`` at ``ref`` into the new folder ``target``; blocks.

    A copy is taken when git does not reach GitHub or takes long, and first where that was
    so before. Raises RuntimeError as :func:`git_backend.clone_repo` does.
    """
    kind = settings.sources().kind
    if kind == OFFICIAL or not (url.startswith(_GITHUB) and ref):
        return git_backend.clone_repo(url, target, ref=ref)
    wanted = f"{url.rstrip('/').removesuffix('.git')}@{ref}"
    with tempfile.TemporaryDirectory(prefix="kt-copy-") as made:
        copy = Path(made) / "package"
        copy_first = kind == CHINA or good_way(_GITHUB) == COPIES
        if not (copy_first and _copied(wanted, copy)):
            try:
                git_backend.clone_repo(
                    url, target, ref=ref, slow=lambda: _copied(wanted, copy)
                )
                return remember(_GITHUB, _GITHUB)
            except RuntimeError:
                if not (copy.exists() or _copied(wanted, copy)):
                    raise
        if target.exists():
            _force_rmtree(target)
        shutil.copytree(copy, target)
    remember(_GITHUB, COPIES)
    logger.info("Package from KT's own copy", package=url, source=host_of(COPIES))


def _copied(wanted: str, target: Path) -> bool:
    """Put the copy of ``wanted`` to ``target``; whether there is one that is whole."""
    new = target.with_name("new")
    shutil.rmtree(new, ignore_errors=True)
    try:
        with client(timeout=20) as asking:
            answer = asking.get(f"{COPIES}copies.json").raise_for_status()
        found = answer.json()["copies"].get(wanted)
        if not found:
            return False
        archive = target.with_name("copy.zip")
        download_to(f"{COPIES}{found['file']}", archive, found["sha256"])
        with unpacked(str(archive)) as folder:
            shutil.copytree(folder, new)
        new.replace(target)
    except (httpx.HTTPError, DownloadError, RuntimeError, OSError) as error:
        logger.debug("No copy of a package", package=wanted, error=str(error))
        return False
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        logger.warning("The list of copies cannot be read", error=str(error))
        return False
    return True


__all__ = ["COPIES", "bring"]
