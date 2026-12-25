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


def film(path: Path, seconds: int, *, sound: bool = True) -> Path:
    """A video of 160x120 that goes from black to red, with a tone."""
    av = pytest.importorskip("av")
    with av.open(str(path), "w") as out:
        shown = out.add_stream("mpeg4", rate=10)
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
