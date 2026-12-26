"""Write ``llm/voice/local/wheels.py``: the files of transcribe.cpp that KT fetches itself.

python scripts/voice_wheels.py TRANSCRIBE_CPP_VERSION
"""

import sys
from pathlib import Path

from browser_wheels import entry, files_of, systems_of

OUT = Path(__file__).parents[1] / "src/kohakuterrarium/llm/voice/local/wheels.py"
HEAD = '''"""The files of transcribe.cpp by system; written by ``scripts/voice_wheels.py``."""

from kohakuterrarium.utils.fetching.wheels import FILES, Wheel

'''


def main() -> None:
    [version] = sys.argv[1:]
    [python] = [
        entry(file)
        for file in files_of("transcribe-cpp", version)
        if file["filename"].endswith("-none-any.whl")
    ]
    found = {}
    for file in files_of("transcribe-cpp-native", version):
        if "-py3-none-" in file["filename"] and "musllinux" not in file["filename"]:
            for system in systems_of(file["filename"]):
                found[system] = entry(file)
    rows = "".join(f'"{key}": {found[key]},\n' for key in sorted(found))
    text = f'{HEAD}VERSION = "{version}"\nPYTHON = {python}\nNATIVE = {{\n{rows}}}\n'
    OUT.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
