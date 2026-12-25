"""Small sounds and videos, made anew for each test."""

import io
import math
import struct
import wave
from fractions import Fraction
from pathlib import Path

import pytest
from PIL import Image

RATE = 16_000


def desk_sound(seconds: float, pitch: float = 440.0, level: float = 0.25) -> bytes:
    """A tone as a desk gives its sound: 16 bit stereo at 48 kHz, without a head."""
    turn, high = 2 * math.pi * pitch / 48_000, 32767 * level
    samples = (int(high * math.sin(turn * i)) for i in range(round(seconds * 48_000)))
    return b"".join(struct.pack("<hh", one, one) for one in samples)


def _wave(seconds: float, level: float) -> bytes:
    """A tone of 440 Hz, ``level`` of full scale, as 16 bit samples."""
    turn = 2 * math.pi * 440 / RATE
    second = b"".join(
        struct.pack("<h", int(32767 * level * math.sin(turn * i))) for i in range(RATE)
    )
    return (second * math.ceil(seconds))[: int(seconds * RATE) * 2]


def tone(seconds: float, level: float = 0.25) -> bytes:
    """A WAV file with one tone."""
    made = io.BytesIO()
    with wave.open(made, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(_wave(seconds, level))
    return made.getvalue()


def sounding(path: Path, codec: str, seconds: int = 3) -> Path:
    """The tone as ``codec`` in the kind of file that the name of ``path`` says."""
    av = pytest.importorskip("av")
    with av.open(str(path), "w") as out:
        track = out.add_stream(codec, rate=48_000, layout="mono")
        coder = track.codec_context
        coder.open()
        size = coder.frame_size or 1024
        fit = av.AudioResampler(coder.format, "mono", 48_000, frame_size=size)
        with av.open(io.BytesIO(tone(seconds))) as wav:
            for frame in [*wav.decode(audio=0), None]:
                for one in fit.resample(frame):
                    out.mux(track.encode(one))
        out.mux(track.encode(None))
    return path


def film(path: Path, seconds: int, *, sound: bool = True, codec: str = "mpeg4") -> Path:
    """A video of 160x120 that goes from black to red, with a tone."""
    av = pytest.importorskip("av")
    with av.open(str(path), "w") as out:
        shown = out.add_stream(codec, rate=10)
        size = shown.codec_context
        size.width, size.height, size.pix_fmt = 160, 120, "yuv420p"
        heard = out.add_stream("aac", rate=RATE, layout="mono") if sound else None
        for at in range(seconds * 10):
            red = 255 * at // (seconds * 10)
            frame = av.VideoFrame.from_image(Image.new("RGB", (160, 120), (red, 0, 0)))
            frame.pts, frame.time_base = at, Fraction(1, 10)
            out.mux(shown.encode(frame))
        out.mux(shown.encode(None))
        if heard is not None:
            samples = _wave(seconds, 0.25)
            for start in range(0, len(samples) - 2047, 2048):
                frame = av.AudioFrame(format="s16", layout="mono", samples=1024)
                frame.planes[0].update(samples[start : start + 2048])
                frame.sample_rate, frame.pts = RATE, start // 2
                out.mux(heard.encode(frame))
            out.mux(heard.encode(None))
    return path
