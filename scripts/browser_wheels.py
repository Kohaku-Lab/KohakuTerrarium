"""Write ``browser/program/wheels.py``: the files of Playwright that KT fetches itself.

    python scripts/browser_wheels.py PLAYWRIGHT_VERSION GREENLET_VERSION

Run it when the ``browser-use`` extra moves to another version.
"""

import json
import re
import sys
import urllib.request
from pathlib import Path

OUT = Path(__file__).parents[1] / "src/kohakuterrarium/browser/program/wheels.py"
SYSTEMS = (
    (r"win_amd64", "win-amd64"),
    (r"win_arm64", "win-arm64"),
    (r"macosx_\d+_\d+_x86_64", "mac-amd64"),
    (r"macosx_\d+_\d+_arm64", "mac-arm64"),
    (r"manylinux.*x86_64", "linux-amd64"),
    (r"manylinux.*aarch64", "linux-arm64"),
)
HEAD = '''"""The files of Playwright for each system; written by ``scripts/browser_wheels.py``."""

from kohakuterrarium.utils.fetching.wheels import FILES, Wheel

'''


def files_of(name: str, version: str) -> list[dict]:
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    with urllib.request.urlopen(url) as answer:
        return json.load(answer)["urls"]


def systems_of(filename: str) -> list[str]:
    if "macosx" in filename and "universal2" in filename:
        return ["mac-amd64", "mac-arm64"]
    return [ours for tag, ours in SYSTEMS if re.search(tag, filename)]


def entry(file: dict) -> str:
    path = file["url"].partition("/packages/")[2]
    folder, _, name = path.rpartition("/")
    return (
        f'Wheel(f"{{FILES}}{folder}/"\n"{name}",\n'
        f'"{file["digests"]["sha256"]}", {file["size"]})'
    )


def main() -> None:
    playwright, greenlet = sys.argv[1:]
    drivers, binders = {}, {}
    for file in files_of("playwright", playwright):
        if file["filename"].endswith(".whl") and "universal2" not in file["filename"]:
            for system in systems_of(file["filename"]):
                drivers[system] = entry(file)
    for file in files_of("greenlet", greenlet):
        python = re.search(r"-cp(\d+)-cp\1-", file["filename"])
        for system in systems_of(file["filename"]) if python else []:
            binders[f"cp{python[1]}-{system}"] = entry(file)
    text = HEAD + f'VERSION = "{playwright}"\n'
    for name, found in (("PLAYWRIGHT", drivers), ("GREENLET", binders)):
        rows = "".join(f'"{key}": {found[key]},\n' for key in sorted(found))
        text += f"{name} = {{\n{rows}}}\n"
    OUT.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
