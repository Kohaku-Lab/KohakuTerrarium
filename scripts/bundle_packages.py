"""Put the packages pinned in ``packaging/bundled-packages.json`` into the source tree.

Run before the wheel or a release tree is built. Each package is fetched at its
commit and packed into ``src/kohakuterrarium/bundled_packages/<name>.zip`` without its
history and tests; ``index.json`` beside them says where each came from. It is an
archive because the Android build takes the ``.py`` files out of every folder.

A pin that is behind the newest release of its package is said and stays no failure; who
builds without a network hears nothing.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PINS = ROOT / "packaging" / "bundled-packages.json"
TARGET = ROOT / "src" / "kohakuterrarium" / "bundled_packages"
# How long to wait before the repository is asked again, once it did not answer.
PAUSES_SECONDS = (10, 60)
# How long the look for a newer release may take.
LOOK_SECONDS = 20
RELEASE = re.compile(r"refs/tags/(v?(\d+)\.(\d+)\.(\d+))$", re.MULTILINE)
LEFT_OUT = shutil.ignore_patterns(".git*", "tests", "__pycache__", "*.pyc")


def fetch(pin: dict[str, str], checkout: Path) -> None:
    """Fetch exactly the pinned commit into ``checkout``."""
    checkout.mkdir()

    def git(*command: str, check: bool = True) -> bool:
        done = subprocess.run(["git", *command], cwd=checkout, check=check)
        return done.returncode == 0

    git("init", "--quiet")
    wanted = ("--depth", "1", pin["repository"], pin["commit"])
    for pause in (*PAUSES_SECONDS, None):
        if git("fetch", "--quiet", *wanted, check=pause is None):
            break
        time.sleep(pause)
    git("checkout", "--quiet", "FETCH_HEAD")


def newest_release(repository: str) -> str:
    """The highest released version among the tags of ``repository``; empty when it does
    not answer."""
    asked = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    command = ["git", "ls-remote", "--tags", "--refs", repository]
    options = {"capture_output": True, "text": True, "timeout": LOOK_SECONDS}
    try:
        told = subprocess.run(command, env=asked, **options)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    found = RELEASE.findall(told.stdout)
    return max(found, key=lambda one: tuple(map(int, one[1:])))[0] if found else ""


def pins_behind(pins: dict[str, dict[str, str]]) -> list[str]:
    """A sentence for each package of which a newer version than the pinned one is out."""
    said = []
    for name, pin in pins.items():
        newest = newest_release(pin["repository"])
        here, there = (
            tuple(map(int, re.findall(r"\d+", version)[:3]))
            for version in (pin["version"], newest)
        )
        if there > here:
            said.append(
                f"{name} {newest} is out, and this build brings {pin['version']} "
                f"(packaging/{PINS.name})"
            )
    return said


def bundle(pins: dict[str, dict[str, str]], target: Path) -> None:
    """Replace ``target`` with the pinned packages."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        for name, pin in pins.items():
            fetch(pin, Path(scratch) / name)
            if not (Path(scratch) / name / "kohaku.yaml").is_file():
                raise SystemExit(f"{name}: no kohaku.yaml at {pin['commit']}")
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)
        for name in pins:
            kept = Path(scratch) / "kept" / name
            shutil.copytree(Path(scratch) / name, kept, ignore=LEFT_OUT)
            shutil.make_archive(str(target / name), "zip", kept)
    (target / "index.json").write_text(json.dumps(pins, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=TARGET)
    out = parser.parse_args().out
    pins = json.loads(PINS.read_text(encoding="utf-8"))
    bundle(pins, out)
    print(f"bundled {', '.join(pins)} into {out}")
    for sentence in pins_behind(pins):
        on_github = os.environ.get("GITHUB_ACTIONS") == "true"
        print(f"::warning::{sentence}" if on_github else f"warning: {sentence}")


if __name__ == "__main__":
    main()
