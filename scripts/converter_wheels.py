"""Write ``core/given/played/converter/wheels.py``: the files of PyAV that KT fetches itself.

python scripts/converter_wheels.py PYAV_VERSION
"""

import re
import sys
from pathlib import Path

from browser_wheels import entry, files_of, systems_of

OUT = (
    Path(__file__).parents[1]
    / "src/kohakuterrarium/core/given/played/converter/wheels.py"
)
HEAD = '''"""The files of PyAV by Python and system; written by ``scripts/converter_wheels.py``."""

from kohakuterrarium.utils.fetching.wheels import FILES, Wheel

'''


def main() -> None:
    [version] = sys.argv[1:]
    found = {}
    for file in files_of("av", version):
        name = file["filename"]
        python = re.search(r"-(cp\d+)-(?:abi3|\1t?)-", name)
        if python is None or "musllinux" in name:
            continue
        free = "t" if f"{python[1]}t" in name else ""
        for system in systems_of(name):
            found[f"{python[1]}{free}-{system}"] = entry(file)
    rows = "".join(f'"{key}": {found[key]},\n' for key in sorted(found))
    text = f'{HEAD}VERSION = "{version}"\nPYAV = {{\n{rows}}}\n'
    OUT.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
