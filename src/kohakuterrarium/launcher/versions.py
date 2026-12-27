"""Order release version strings without third-party packages.

Handles the shapes releases use: ``2.2.1``, ``2.2.1rc1``,
``2.2.1.dev20261031120000+abc123`` and ``2.2.1rc2.dev20261031``. A development build
sorts before what it leads to: its pre-release, or all of them, and these before the
final release.
"""

import re

_VERSION = re.compile(
    r"^v?(?P<release>\d+(?:\.\d+)*)"
    r"(?:\.?(?P<pre>a|b|rc)(?P<pre_n>\d+))?"
    r"(?:\.?dev(?P<dev>\d+))?"
)
_PRE_RANK = {"a": 1, "b": 2, "rc": 3}
_FINAL_RANK = 4
_NO_DEV = float("inf")


def version_key(version: str) -> tuple | None:
    """Return a sortable key for ``version``, or ``None`` when it is not parseable."""
    match = _VERSION.match(version.split("+", 1)[0].strip())
    if match is None:
        return None
    release = [int(part) for part in match["release"].split(".")]
    while len(release) > 1 and release[-1] == 0:
        release.pop()
    dev = _NO_DEV if match["dev"] is None else int(match["dev"])
    if match["pre"]:
        rank, number = _PRE_RANK[match["pre"]], int(match["pre_n"])
    elif match["dev"] is not None:
        rank, number = 0, 0
    else:
        rank, number = _FINAL_RANK, 0
    return (tuple(release), rank, number, dev)


def is_candidate(version: str) -> bool:
    """Whether ``version`` was given out to be tried before its release (``3.0.0rc1``)."""
    match = _VERSION.match(version)
    return match is not None and bool(match["pre"]) and match["dev"] is None


def is_final(version: str) -> bool:
    """Whether ``version`` is a release, and neither a candidate nor a nightly."""
    key = version_key(version)
    return key is not None and key[1:] == (_FINAL_RANK, 0, _NO_DEV)


def is_newer(candidate: str, current: str) -> bool:
    """Whether ``candidate`` is strictly newer; unparseable versions never are."""
    a, b = version_key(candidate), version_key(current)
    return a is not None and b is not None and a > b


__all__ = ["is_candidate", "is_final", "is_newer", "version_key"]
