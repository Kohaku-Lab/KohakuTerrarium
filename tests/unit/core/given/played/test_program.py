"""What KT makes of the answers of the programs ffmpeg and ffprobe."""

import os
import sys
from pathlib import Path

import pytest

from kohakuterrarium.core.given.played.converter.program import ProgramConverter
from kohakuterrarium.core.given.played.recording import NotPlayable

# Tells of a sound of two seconds; the first answers lack their last sign.
_PROBE = """\
import json, sys
from pathlib import Path
asked = Path(sys.argv[1])
with asked.open("a") as file:
    file.write(".")
sound = {"index": 0, "codec_type": "audio", "codec_name": "pcm_s16le"}
said = json.dumps({"streams": [sound], "format": {"duration": "2.0"}})
print(said if len(asked.read_text()) > int(sys.argv[2]) else said[:-1])
"""


def _on_the_path(folder: Path, cut_off: int) -> None:
    script = folder / "probe.py"
    script.write_text(_PROBE, encoding="utf-8")
    line = f'"{sys.executable}" "{script}" "{folder / "asked"}" {cut_off}\n'
    for name in ("ffmpeg", "ffprobe"):
        if os.name == "nt":
            (folder / f"{name}.bat").write_text(f"@{line}", encoding="utf-8")
        else:
            (folder / name).write_text(f"#!/bin/sh\n{line}", encoding="utf-8")
            (folder / name).chmod(0o755)


def test_an_answer_without_its_end_is_asked_for_again(tmp_path, monkeypatch):
    sound = tmp_path / "talk.wav"
    sound.write_bytes(b"RIFF")
    monkeypatch.setenv("PATH", str(tmp_path))
    _on_the_path(tmp_path, cut_off=1)
    assert ProgramConverter().about(sound).seconds == 2.0

    _on_the_path(tmp_path, cut_off=99)
    with pytest.raises(NotPlayable, match="talk.wav"):
        ProgramConverter().about(sound)
