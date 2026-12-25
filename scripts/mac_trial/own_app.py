"""An installed Chrome or Edge as an app of another name, so that macOS takes it for one.

Three ways to get there; nothing of the installed app is changed.
"""

import plistlib
import shutil
import subprocess
from pathlib import Path

BUNDLE = "org.kohaku-lab.kohakuterrarium.browser"
# What would make the copy open the user's links and files, or update itself.
NOT_ITS_OWN = ("CFBundleURLTypes", "CFBundleDocumentTypes", "NSUserActivityTypes")
UPDATER = ("KS", "SM")


def linked(app: Path, folder: Path) -> Path:
    """A new ``Info.plist`` and program file; everything else is a link to the app."""
    return _linked(app, folder, sign=False)


def linked_signed(app: Path, folder: Path) -> Path:
    """The same, and the program file carries a signature of this Mac alone."""
    return _linked(app, folder, sign=True)


def whole(app: Path, folder: Path) -> Path:
    """A copy of the app that shares its blocks on the disk, signed anew."""
    target = _place(app, folder)
    _run("/bin/cp", "-cR", app, target)
    _rename(app, target)
    _run("/usr/bin/codesign", "--force", "--deep", "--sign", "-", target)
    return _program(app, target)


def _linked(app: Path, folder: Path, sign: bool) -> Path:
    target = _place(app, folder)
    contents = target / "Contents"
    (contents / "MacOS").mkdir(parents=True)
    for part in (app / "Contents").iterdir():
        if part.name not in ("Info.plist", "MacOS", "_CodeSignature"):
            (contents / part.name).symlink_to(part)
    _rename(app, target)
    program = _program(app, target)
    # signed before it lies in the app, else all of the app would have to be
    loose = folder / "program"
    shutil.copy2(app / "Contents" / "MacOS" / program.name, loose)
    if sign:
        _run("/usr/bin/codesign", "--force", "--sign", "-", loose)
    loose.rename(program)
    return program


def _place(app: Path, folder: Path) -> Path:
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    return folder / f"KohakuTerrarium {app.name}"


def _rename(app: Path, target: Path) -> None:
    about = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    kept = {
        name: value
        for name, value in about.items()
        if name not in NOT_ITS_OWN and not name.startswith(UPDATER)
    }
    name = f"KohakuTerrarium {app.stem}"
    kept |= {
        "CFBundleIdentifier": f"{BUNDLE}.{app.stem.replace(' ', '-').lower()}",
        "CFBundleName": name,
        "CFBundleDisplayName": name,
        "LSUIElement": True,
    }
    (target / "Contents" / "Info.plist").write_bytes(plistlib.dumps(kept))


def _program(app: Path, target: Path) -> Path:
    about = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    return target / "Contents" / "MacOS" / about["CFBundleExecutable"]


def _run(*words: object) -> None:
    done = subprocess.run([str(w) for w in words], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"{words[0]} ended with {done.returncode}: {done.stderr}")
