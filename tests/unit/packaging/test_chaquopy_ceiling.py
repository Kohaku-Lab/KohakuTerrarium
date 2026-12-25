"""The audit of Android dependencies, over hand-made install reports of pip.

Chaquopy ships at most numpy 1.26.2, lxml 5.3.0, pyyaml 6.0.3 and cryptography 42.0.8.
"""

import pytest

from tests.helpers.scripts import load_script

audit = load_script("packaging/android/check_chaquopy_ceiling.py")


@pytest.mark.parametrize(
    ("package", "requires", "blocked"),
    [
        ("libcst", ["pyyaml>=6.0.0"], []),
        ("example", ["LXML>=6.1.1"], ["lxml"]),
        ("example", ["PyYAML==99.0.0"], ["pyyaml"]),
        # Installed on Android from a wheel of ours, so what it asks for counts.
        ("kohakuvault", ["numpy>=2.0.0"], ["numpy"]),
        # Neither of these is installed on Android.
        ("lxml_html_clean", ["lxml>=6.1.1"], []),
        ("KohakuTerrarium", ["bcrypt>=4.0.0"], []),
        # Android takes httpx with this extra, and safetensors without the other.
        ("httpx", ["Brotli>=99.0.0 ; extra == 'brotli'"], ["brotli"]),
        ("safetensors", ["numpy>=99.0.0 ; extra == 'numpy'"], []),
        ("libcst", ['pyyaml>=99.0.0 ; python_version >= "3.14"'], []),
        ("libcst", ['pyyaml>=99.0.0 ; python_version < "3.13"'], []),
        ("libcst", ['pyyaml>=99.0.0 ; platform_machine == "aarch64"'], ["pyyaml"]),
        ("pywin", ['pyyaml>=99.0.0 ; sys_platform == "win32"'], []),
    ],
    ids=[
        *("under", "over", "pinned", "own-wheel", "dropped-asks", "dropped-asked"),
        *("active-extra", "other-extra", "newer-python", "older-python"),
        *("android", "windows"),
    ],
)
def test_a_floor_above_what_chaquopy_ships_blocks_the_build(package, requires, blocked):
    metadata = {"name": package, "version": "1.0", "requires_dist": requires}
    found = audit.analyse({"install": [{"metadata": metadata}]})
    assert [blocker.dep.lower() for blocker in found] == blocked
    assert all(blocker.demander == package for blocker in found)


def test_the_highest_floor_is_the_one_told():
    report = [
        {"metadata": {"name": name, "version": "1", "requires_dist": [spec]}}
        for name, spec in {"a": "numpy>=1.0", "b": "numpy>=2.0", "c": "numpy"}.items()
    ]
    (blocker,) = audit.analyse({"install": report})
    assert (blocker.demander, str(blocker.floor)) == ("b", "2.0")
    assert str(blocker.ceiling) == "1.26.2"
