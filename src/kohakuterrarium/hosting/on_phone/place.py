"""Where programs lie in KT's app on a phone, and how one is started by its name.

Android starts only files that came with the app, so the app brings a loader, bash and git.
Each program is a link to the loader in ``bin``; its neighbour with a dot before the name
leads to the file the loader runs (``packaging/android/programs/README.md``).
"""

import os
import shutil
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_dir

# The folder of the app with its native libraries; it is another one after each update.
LIBRARIES = "KT_NATIVE_LIB_DIR"
LOADER = "libktmusl.so"
TOOLS = {
    "bash": "libbash.so",
    "git": "libgit.so",
    # What git starts for a repository that lies on the phone itself.
    "git-upload-pack": "libgit.so",
    "git-receive-pack": "libgit.so",
    "git-remote-http": "libgitremote.so",
    "git-remote-https": "libgitremote.so",
}
# The end of the name of a link that is not in its place yet.
_FRESH = "~"


def libraries() -> Path | None:
    """The folder with the loader, None where KT runs in no app that has it."""
    named = os.environ.get(LIBRARIES, "")
    folder = Path(named)
    return folder if named and (folder / LOADER).is_file() else None


def programs_folder() -> Path:
    """The folder for programs, their links and what is downloaded for them."""
    return config_dir() / "programs"


def bin_folder() -> Path:
    """The folder on PATH with a link for each program."""
    return programs_folder() / "bin"


def link_program(name: str, program: Path) -> None:
    """Let ``name`` on PATH start ``program``, also while an older one runs."""
    _link(bin_folder() / f".{name}", program)
    _link(bin_folder() / name, libraries() / LOADER)


def unlink_program(name: str) -> None:
    """Take ``name`` from PATH."""
    for link in (name, f".{name}"):
        (bin_folder() / link).unlink(missing_ok=True)


def prepare(certificates: str = "") -> None:
    """Put bash, git and what is installed on the PATH of this process and its children.

    ``certificates`` is a file in PEM form for git. Nothing happens without the loader.
    """
    folder = libraries()
    if folder is None:
        return
    links = bin_folder()
    links.mkdir(parents=True, exist_ok=True)
    for name, library in TOOLS.items():
        if (folder / library).is_file():
            _link(links / name, folder / library)
    for target in links.glob(".*"):
        if target.is_file() and not target.name.endswith(_FRESH):
            link_program(target.name[1:], target.resolve())
        else:
            unlink_program(target.name[1:])
    _set_environment(folder, links, certificates)


def _link(link: Path, target: Path) -> None:
    fresh = link.with_name(link.name + _FRESH)
    fresh.unlink(missing_ok=True)
    fresh.symlink_to(target)
    fresh.replace(link)


def _set_environment(folder: Path, links: Path, certificates: str) -> None:
    known = os.environ.get("PATH", "").split(os.pathsep)
    path = [str(links), *(one for one in known if one and one != str(links))]
    if "/system/bin" not in path:
        path.append("/system/bin")
    templates = programs_folder() / "git-templates"
    templates.mkdir(exist_ok=True)
    os.environ |= {
        "PATH": os.pathsep.join(path),
        "KT_APP_LOADER": str(folder / LOADER),
        "GIT_EXEC_PATH": str(links),
        "GIT_TEMPLATE_DIR": str(templates),
    }
    if bash := shutil.which("bash"):
        os.environ["SHELL"] = bash
    if certificates:
        os.environ.setdefault("GIT_SSL_CAINFO", certificates)


__all__ = [
    "LIBRARIES",
    "LOADER",
    "TOOLS",
    "bin_folder",
    "libraries",
    "link_program",
    "prepare",
    "programs_folder",
    "unlink_program",
]
