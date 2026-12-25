"""``utils/platform/long_path.py``: Windows with its switch for long paths off."""

import ctypes
import os

import pytest

from kohakuterrarium.utils.platform.long_path import allow_long_paths


@pytest.mark.skipif(os.name != "nt", reason="only Windows has the limit")
def test_a_python_that_did_not_ask_for_long_paths_gets_them(tmp_path):
    """The bit is what Python's manifest and the registry set together at its start."""
    system = ctypes.WinDLL("ntdll")
    system.RtlGetCurrentPeb.restype = ctypes.c_void_p
    flags = ctypes.c_ubyte.from_address(system.RtlGetCurrentPeb() + 3)
    before = flags.value
    deep = tmp_path / ("a" * 200) / ("b" * 200)
    try:
        flags.value = before & ~0x80
        with pytest.raises(OSError):
            deep.mkdir(parents=True)
        assert allow_long_paths()
        deep.mkdir(parents=True, exist_ok=True)
        (deep / "x").write_text("x")
        assert (deep / "x").read_text() == "x"
    finally:
        flags.value = before
        allow_long_paths()
