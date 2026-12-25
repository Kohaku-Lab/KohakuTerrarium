"""Find the paths of the repository that a document names in backticks."""

import posixpath
import re
from functools import lru_cache
from pathlib import PurePosixPath

from tests.unit.cli.documented.reading import ROOT
from tests.unit.docs.links.reading import repository

PAGE = "src/kohakuterrarium-frontend"
# Where a path may start, besides the folder of the document and those above it.
STARTS = (
    "",
    "src/kohakuterrarium",
    f"{PAGE}/src",
    PAGE,
    "tests",
    "tests/e2e",
    "tests/integration",
    "tests/unit",
)
# These tell what was somewhere earlier, quote plans, or are read by models.
_LEFT_OUT = re.compile(
    r"docs/(adr|decisions|plans|superpowers)/|.*/module-layout-"
    r"|src/kohakuterrarium/builtin_skills/.*/|.*/creature/prompts?/|.*/creature/system"
)
# Made by a build or by a KT that runs, so that no file of the repository is it.
MADE = re.compile(
    r"(src/kohakuterrarium/)?web_dist/|build/|bin/(manifest|licences)\.json|runtime/"
    r"|mirror/|users/carried_over\.json|kept/running\.json|run/output\.json"
    r"|static_dir/|remote-access/|computer/(desks|seat|android/phones)/|prompts/|temp/"
)
# Everywhere else a path may be one of the reader's own project.
_ABOUT_KT = re.compile(
    r"docs/[^/]+/(dev|concepts)/|[^/]+\.md$|(src|tests|packaging|extensions)/"
)
_OURS = re.compile(r"(src/kohakuterrarium|tests|examples|docs|scripts|packaging)/")
_BLOCK = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1", re.DOTALL | re.MULTILINE)
_PATH = re.compile(r"(?<!`)`((?:[\w.-]*\w[\w.-]*/|\.\.?/)+[\w.-]+/?)`(?!`)")


def documents() -> list[str]:
    """All Markdown of the repository but what tells of earlier places."""
    return sorted(
        name
        for name in repository()
        if name.endswith(".md") and not _LEFT_OUT.match(name)
    )


@lru_cache(maxsize=1)
def _first_folders() -> frozenset[str]:
    """The names a path of the repository can begin with."""
    found = set()
    for name in repository():
        for start in STARTS[:4]:
            below = name.removeprefix(f"{start}/") if start else name
            if below != name or not start:
                found.add(below.partition("/")[0])
    return frozenset(found)


def _is_there(path: str) -> bool:
    path = posixpath.normpath(path)
    module, _, _ = path.rpartition(".")
    # A module without its ending, or a name in one.
    return bool({path, f"{path}.py", f"{module}.py", module} & repository())


def _names_something(path: str, document: str) -> bool:
    if path.startswith(("./", "../")):
        return _is_there(posixpath.join(posixpath.dirname(document), path))
    folders = [str(folder) for folder in PurePosixPath(document).parents]
    if any(_is_there(posixpath.join(start, path)) for start in (*STARTS, *folders)):
        return True
    if not document.endswith("README.md") or folders[0] == ".":
        return False
    end = f"/{path.rstrip('/')}"
    return any(
        one.startswith(f"{folders[0]}/") and one.endswith(end) for one in repository()
    )


def _is_about_kt(path: str, document: str) -> bool:
    if _OURS.match(path):
        return True
    return bool(_ABOUT_KT.match(document)) and (
        path.endswith("/")
        or path.startswith("../")
        or bool(PurePosixPath(path).suffix)
        or path.partition("/")[0] in _first_folders()
    )


def _in(text: str) -> list[str]:
    return list(dict.fromkeys(_PATH.findall(_BLOCK.sub("", text))))


def named_paths(document: str) -> list[str]:
    """The paths of the repository that ``document`` names, as they are written."""
    text = (ROOT / document).read_text(encoding="utf-8")
    return [path for path in _in(text) if _is_about_kt(path, document)]


def wrong_in(text: str, document: str) -> list[str]:
    """The paths in ``text`` of ``document`` that name no file and no folder."""
    return [
        path
        for path in _in(text)
        if _is_about_kt(path, document)
        and not MADE.match(path)
        and not _names_something(path, document)
    ]


def wrong_paths(document: str) -> list[str]:
    """What :func:`wrong_in` finds in the whole ``document``."""
    return wrong_in((ROOT / document).read_text(encoding="utf-8"), document)
