"""``pip install -e .`` on a Windows with its default limit of 260 characters for a path."""

import tomllib
from pathlib import Path, PurePosixPath

import pytest

ROOT = Path(__file__).resolve().parents[3]
LICENCES = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["license-files"]
# Where pip builds for a user with the longest name Windows takes, and the longest folder it makes.
BUILT_IN = (
    rf"C:\Users\{'u' * 20}\AppData\Local\Temp\pip-ephem-wheel-cache-12345678\wheels"
    rf"\12\34\56\{'7' * 50}\tmp12345678\.tmp-12345678"
    r"\kohakuterrarium-3.0.0rc1.dist-info\licenses"
)
LONGEST_FOLDER = 247


@pytest.mark.parametrize("licence", LICENCES)
def test_pip_can_make_the_folder_of_each_licence(licence):
    assert (ROOT / licence).is_file()
    folder = PurePosixPath(licence).parent
    assert len(BUILT_IN) + len(f"/{folder}" if folder.name else "") <= LONGEST_FOLDER
