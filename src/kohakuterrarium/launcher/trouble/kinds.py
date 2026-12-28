"""Which of the few troubles of a start an error is."""

import errno
import urllib.error
from collections.abc import Iterator

from kohakuterrarium.launcher._lock import LockBusy
from kohakuterrarium.launcher.downloader import DownloadError
from kohakuterrarium.launcher.feeds import FeedError, NotOfferedError, OtherPythonError
from kohakuterrarium.launcher.outside.told import (
    NOT_ALLOWED,
    PROXY,
    PROXY_SIGN_IN,
    UNTRUSTED,
    way_of,
)
from kohakuterrarium.launcher.package_install import SITE, PackageInstall
from kohakuterrarium.launcher.paths import runtime_dir
from kohakuterrarium.launcher.tree_ops import HeldError
from kohakuterrarium.launcher.trouble import words
from kohakuterrarium.launcher.trouble.managed import repair_there

_FULL = {errno.ENOSPC, errno.EDQUOT}
_REFUSED = {errno.EACCES, errno.EPERM, errno.EROFS}
# Windows: a file another program has open is refused too
_IN_USE = {32, 33}

_IN_THE_WAY = {
    PROXY_SIGN_IN: words.PROXY_SIGN_IN,
    PROXY: words.PROXY_REFUSED,
    UNTRUSTED: words.NOT_TRUSTED,
    NOT_ALLOWED: words.NOT_ALLOWED,
}

# troubles of the computer: another way to get a release meets them as well
OF_THE_COMPUTER = (words.DISK_FULL, words.NOT_WRITABLE, words.HELD)
# troubles of the list of versions, which say nothing about what is installed here
OF_THE_LIST = (words.NO_LIST, words.NOT_OFFERED)


def _causes(error: BaseException | None) -> Iterator[BaseException]:
    while error is not None:
        yield error
        error = error.__cause__


def trouble_of(error: BaseException) -> str:
    """The English sentence of ``words`` for ``error``."""
    for cause in _causes(error):
        if isinstance(cause, LockBusy):
            return words.BUSY
        if isinstance(cause, HeldError):
            return words.HELD
        if isinstance(cause, urllib.error.URLError):
            way = way_of(cause)
            return _IN_THE_WAY.get(way.kind if way else "", words.NO_DOWNLOAD)
        if isinstance(cause, OSError):
            if cause.errno in _FULL:
                return words.DISK_FULL
            in_use = getattr(cause, "winerror", None) in _IN_USE
            if cause.errno in _REFUSED and not in_use:
                return words.NOT_WRITABLE
    match error:
        case OtherPythonError():
            return words.NO_RELEASE
        case NotOfferedError():
            return words.NOT_OFFERED
        case FeedError() if not isinstance(error.__cause__, OSError):
            return words.NO_LIST
        case FeedError() | DownloadError():
            return words.NO_DOWNLOAD
    return words.NO_RELEASE


def said(trouble: str, package: PackageInstall | None = None) -> str:
    """``trouble`` in the language of the system, with what the person can do."""
    trouble = trouble or words.NO_RELEASE
    if package is not None and trouble == words.NO_RELEASE:
        if command := package.repair_command():
            return words.say(words.PACKAGE_BROKEN, command=command)
        return words.say(words.PACKAGE_BROKEN_THERE, how=repair_there(package))
    return words.say(trouble, site=SITE, folder=str(runtime_dir()))


__all__ = ["OF_THE_COMPUTER", "OF_THE_LIST", "said", "trouble_of"]
