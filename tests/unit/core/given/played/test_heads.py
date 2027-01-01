"""What KT reads from the head of a recording, against what FFmpeg says of the same file."""

import subprocess
import sys

import pytest

from kohakuterrarium.core.given.played.converter.here import CONVERTER
from kohakuterrarium.core.given.played.converter.library import LibraryConverter
from kohakuterrarium.core.given.played.converter.program import ProgramConverter
from kohakuterrarium.core.given.played.heads.head import from_head
from kohakuterrarium.core.given.played.pcm.wav import PlainWav, is_plain
from kohakuterrarium.core.given.played.recording import NotPlayable
from tests.helpers.models.recordings import film, sounding, tone

needs_ffmpeg = pytest.mark.skipif(
    ProgramConverter().programs is None, reason="needs ffmpeg"
)

pytest.importorskip("av")

SOUNDS = {
    "a.wav": "pcm_s24le",
    "a.aiff": "pcm_s16be",
    "a.mp3": "libmp3lame",
    "a.flac": "flac",
    "a.opus": "libopus",
    "a.aac": "aac",
    "a.m4a": "aac",
    "a.webm": "libopus",
    "a.mka": "flac",
}
VIDEOS = {"v.mp4": "mpeg4", "v.mov": "mpeg4", "v.mkv": "mpeg4", "v.webm": "libvpx"}


def _facts(told):
    return told.is_video, told.channels, told.rate, told.width, told.height


@pytest.mark.parametrize("name", [*SOUNDS, *VIDEOS])
def test_the_head_says_what_ffmpeg_says(tmp_path, name):
    path = tmp_path / name
    if name in SOUNDS:
        sounding(path, SOUNDS[name])
    else:
        film(path, 3, sound=name != "v.webm", codec=VIDEOS[name])
    told, known = from_head(path), LibraryConverter().about(path)
    assert _facts(told) == _facts(known)
    assert told.seconds == pytest.approx(known.seconds, abs=0.12)

    # A download that broke off anywhere is told as what it is, or as no recording.
    whole = path.read_bytes()
    for end in (*range(1, 200, 7), len(whole) // 3, len(whole) - 1):
        path.write_bytes(whole[:end])
        try:
            assert from_head(path).size == end
        except NotPlayable:
            pass


@pytest.mark.parametrize("codec", ["mpeg4", "mpeg2video"], ids=["avi", "ts"])
def test_a_kind_only_a_converter_opens_is_still_known(tmp_path, codec):
    path = tmp_path / ("a.avi" if codec == "mpeg4" else "a.ts")
    told = from_head(film(path, 2, codec=codec))
    assert told.is_video and not told.codecs


@needs_ffmpeg
def test_the_program_does_what_the_library_does(tmp_path):
    path = film(tmp_path / "walk.mp4", 4)
    library, program = LibraryConverter(), ProgramConverter()
    for converter in (library, program):
        assert converter.about(path).seconds == pytest.approx(4, abs=0.1)
        sound = tmp_path / "part.mp3"
        sound.write_bytes(converter.mp3(path, 1, 2, 48_000, 16_000, False))
        copy = tmp_path / "part.mp4"
        copy.write_bytes(converter.mp4(path, 1, 2, 200_000))
        assert library.about(sound).seconds == pytest.approx(2, abs=0.15)
        about = library.about(copy)
        assert about.seconds == pytest.approx(2, abs=0.3)
        assert about.channels and about.width == 160
        # It turns from black to red: a later picture is redder.
        shown = converter.pictures(path, [0.5, 3.5], 80)
        early, late = (image.convert("RGB").getpixel((40, 30))[0] for _, image in shown)
        assert late > early + 100 and shown[0][1].width == 80
    ours, theirs = (one.loudness(path, 0, 4) for one in (library, program))
    assert ours.lufs == pytest.approx(theirs.lufs, abs=0.5)
    assert ours.peak == pytest.approx(theirs.peak, abs=0.5)


# Deep sound is where the weighting is, a quiet half where the gate is.
@needs_ffmpeg
@pytest.mark.parametrize(
    "made",
    [
        "sine=f=40:d=5",
        "sine=f=4000:r=44100:d=5",
        "sine=f=300:d=8,volume='if(lt(t,4),0.5,0.004)':eval=frame",
        "aevalsrc='0.1*sin(900*t)|0.1*sin(700*t)|0|0.8*sin(300*t)|0.3*sin(1500*t)"
        "|0.2*sin(2500*t)':c=5.1:d=5",
    ],
)
def test_the_library_measures_loudness_as_ffmpeg_does(tmp_path, made):
    path = tmp_path / "made.wav"
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", made, str(path)]
    subprocess.run(command, check=True)
    ours, theirs = (
        one.loudness(path, 0, 10) for one in (LibraryConverter(), ProgramConverter())
    )
    assert ours.lufs == pytest.approx(theirs.lufs, abs=0.15)
    assert ours.peak == pytest.approx(theirs.peak, abs=0.15)
    if is_plain(path):
        without = PlainWav().loudness(path, 0, 10)
        assert without.lufs == pytest.approx(theirs.lufs, abs=0.15)
        assert without.peak == pytest.approx(theirs.peak, abs=0.15)


@pytest.mark.parametrize(
    "version, is_used", [("12.3.0", False), ("14.2.0", True), ("19.2.0", False)]
)
def test_a_pyav_that_kt_cannot_use_is_as_none(tmp_path, monkeypatch, version, is_used):
    (tmp_path / "av").mkdir()
    (tmp_path / "av/__init__.py").touch()
    about = tmp_path / f"av-{version}.dist-info/METADATA"
    about.parent.mkdir()
    about.write_text(f"Metadata-Version: 2.1\nName: av\nVersion: {version}\n")
    monkeypatch.delitem(sys.modules, "av", raising=False)
    monkeypatch.syspath_prepend(tmp_path)
    assert (CONVERTER.uses() == "installed") is is_used


def test_a_sound_without_a_length_is_no_reason_to_fail(tmp_path):
    """A WAV that was streamed says 0 or the largest number as its length."""
    path = tmp_path / "live.wav"
    for size in (b"\0\0\0\0", b"\xff\xff\xff\xff"):
        raw = bytearray(tone(2))
        raw[40:44] = size
        path.write_bytes(raw)
        assert from_head(path).seconds == pytest.approx(2, abs=0.1)
