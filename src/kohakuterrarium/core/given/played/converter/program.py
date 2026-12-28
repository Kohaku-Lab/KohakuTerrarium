"""The converter in the programs ``ffmpeg`` and ``ffprobe`` that the user has on the PATH."""

import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.given.played.converter.protocol import (
    COPY_PRESET,
    COPY_QUALITY,
    COPY_RATE,
    COPY_SIDE,
    COPY_SOUND_BITS,
    FORMATS,
)
from kohakuterrarium.core.given.played.recording import (
    Loudness,
    NotPlayable,
    Recording,
)
from kohakuterrarium.utils.deferred import deferred, deferred_module

if TYPE_CHECKING:
    from PIL import Image

np = deferred_module("numpy")
open_picture = deferred("PIL.Image:open")

# How long one call may take, and how long an answer about the PATH holds.
_CALL_SECONDS = 600.0
_KNOWN_SECONDS = 30.0
_MEASURED = re.compile(r"\n\s+(I|Peak):\s+(-?[\d.]+|-?inf|nan)")
_SILENCE = -69.9
_FADE = 0.005
# What a sound is made of where it is given as numbers.
_RATE, _NUMBER_BYTES = 48_000, 4
# The usual encoder, and the one of systems that leave it out.
_ENCODERS = (
    ("libx264", "-preset", COPY_PRESET, "-crf", COPY_QUALITY),
    ("libopenh264",),
)


def _fitting(side: int) -> str:
    return (
        f"scale=w='min({side},iw)':h='min({side},ih)'"
        ":force_original_aspect_ratio=decrease"
    )


def _seconds(said: Any) -> float:
    try:
        return max(float(said), 0.0)
    except (TypeError, ValueError):
        return 0.0


def _from(start: float) -> list[str]:
    """Where to begin; seeking to 0 would cut into what a codec puts before the sound."""
    return ["-ss", str(start)] if start else []


def _input(path: Path) -> list[str]:
    """The file by its path alone, never as an address or a playlist."""
    only = ["-protocol_whitelist", "file", "-format_whitelist", FORMATS]
    return [*only, "-i", f"file:{path}"]


class ProgramConverter:
    """Runs the programs for each file."""

    def __init__(self) -> None:
        self._known: tuple[str, float, tuple[str, str] | None] = ("", 0.0, None)

    @property
    def programs(self) -> tuple[str, str] | None:
        """``ffmpeg`` and ``ffprobe``, or None unless both are on the PATH."""
        path, now = os.environ.get("PATH", ""), time.monotonic()
        known, until, found = self._known
        if known != path or now >= until:
            both = [shutil.which(name) for name in ("ffmpeg", "ffprobe")]
            # One in the working folder is no program that the user put on the PATH.
            there = all(one and os.path.isabs(one) for one in both)
            found = (both[0], both[1]) if there else None
            self._known = path, now + _KNOWN_SECONDS, found
        return found

    def _run(self, path: Path, *arguments: str, probe: bool = False) -> tuple:
        """What a program wrote to its two outputs."""
        if (programs := self.programs) is None:
            raise NotPlayable(f"{path.name}: ffmpeg is gone")
        first = ["-v", "error"] if probe else ["-nostdin", "-hide_banner"]
        try:
            done = subprocess.run(
                [programs[probe], *first, *arguments],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=_CALL_SECONDS,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise NotPlayable(f"{path.name}: {error}") from error
        said = done.stderr.decode("utf-8", "replace")
        if done.returncode:
            last = said.strip().rpartition("\n")[2]
            raise NotPlayable(f"{path.name}: {last or done.returncode}")
        return done.stdout, said

    def _told(self, path: Path, *shown: str) -> dict:
        """What ``ffprobe`` tells of the file; an answer without its end is asked again."""
        arguments = ["-print_format", "json", *shown, *_input(path)]
        for _ in range(2):
            out, _said = self._run(path, *arguments, probe=True)
            try:
                return json.loads(out)
            except ValueError as error:
                fault = error
        raise NotPlayable(f"{path.name}: {fault}") from fault

    def _asked(self, path: Path) -> tuple[dict, dict | None, dict | None]:
        """What it says of the file, of its moving picture and of its sound."""
        told = self._told(path, "-show_format", "-show_streams")
        tracks = told.get("streams") or []
        picture = next(
            (
                one
                for one in tracks
                if one.get("codec_type") == "video"
                and one.get("width")
                and not (one.get("disposition") or {}).get("attached_pic")
            ),
            None,
        )
        sound = next((o for o in tracks if o.get("codec_type") == "audio"), None)
        if picture is None and sound is None:
            raise NotPlayable(f"{path.name}: neither sound nor picture")
        return told.get("format") or {}, picture, sound

    def about(self, path: Path) -> Recording:
        file, picture, sound = self._asked(path)
        tracks = [track for track in (picture, sound) if track is not None]
        seconds = _seconds(file.get("duration"))
        if not seconds:
            seconds = self._counted(path, tracks[0]["index"])
        return Recording(
            seconds=seconds,
            size=path.stat().st_size,
            container=str(file.get("format_name") or ""),
            codecs=tuple(str(track.get("codec_name")) for track in tracks),
            channels=int((sound or {}).get("channels") or 0),
            rate=int((sound or {}).get("sample_rate") or 0),
            width=int((picture or {}).get("width") or 0),
            height=int((picture or {}).get("height") or 0),
        )

    def _counted(self, path: Path, track: int) -> float:
        shown = ["-select_streams", str(track)]
        shown += ["-show_entries", "packet=pts_time,duration_time"]
        ends = (
            _seconds(one.get("pts_time")) + _seconds(one.get("duration_time"))
            for one in self._told(path, *shown).get("packets") or ()
        )
        return max(ends, default=0.0)

    def samples(
        self, path: Path, start: float, seconds: float
    ) -> Iterator[tuple[int, Any]]:
        channels = max(1, min(2, self.about(path).channels))
        part = [*_from(start), "-t", str(seconds), *_input(path), "-map", "0:a:0"]
        kind = ["-ac", str(channels), "-ar", str(_RATE), "-f", "f32le", "-y"]
        with tempfile.TemporaryDirectory(prefix="kohakuterrarium-sound-") as folder:
            out = Path(folder) / "sound"
            self._run(path, *part, *kind, str(out))
            with out.open("rb") as file:
                while raw := file.read(_RATE * channels * _NUMBER_BYTES):
                    numbers = np.frombuffer(raw, "<f4")
                    yield _RATE, numbers.reshape(-1, channels).T

    def loudness(self, path: Path, start: float, seconds: float) -> Loudness | None:
        part = [*_from(start), "-t", str(seconds), *_input(path)]
        # A cut in the middle of a wave would count as a peak that is not in the sound.
        fades = [f"afade=t=out:st={max(0, seconds - _FADE)}:d={_FADE}"]
        fades += [f"afade=d={_FADE}"] if start else []
        meter = ",".join([*fades, "ebur128=peak=true:framelog=verbose"])
        _, said = self._run(
            path, *part, "-map", "0:a:0", "-af", meter, "-f", "null", "-"
        )
        found = dict(_MEASURED.findall(said.rpartition("Summary:")[2]))
        lufs, peak = float(found.get("I", "nan")), float(found.get("Peak", "nan"))
        return Loudness(
            lufs if lufs > _SILENCE else None, peak if peak > float("-inf") else None
        )

    def mp3(
        self, path: Path, start: float, seconds: float, bits: int, rate: int, wide: bool
    ) -> bytes:
        part = [*_from(start), "-t", str(seconds), *_input(path), "-map", "0:a:0"]
        kind = ["-c:a", "libmp3lame", "-b:a", str(bits), "-ar", str(rate)]
        shape = ["-ac", "2" if wide else "1", "-map_metadata", "-1"]
        return self._run(path, *part, *kind, *shape, "-f", "mp3", "pipe:1")[0]

    def pictures(
        self, path: Path, times: list[float], side: int
    ) -> "list[tuple[float, Image.Image]]":
        _, picture, _ = self._asked(path)
        if picture is None:
            return []
        one = ["-map", f"0:{picture['index']}", "-frames:v", "1", "-vf", _fitting(side)]
        kind = ["-c:v", "png", "-f", "image2pipe", "pipe:1"]
        found = []
        for at in times:
            raw, _ = self._run(path, "-ss", str(at), *_input(path), *one, *kind)
            if raw:
                found.append((at, open_picture(io.BytesIO(raw))))
        return found

    def mp4(self, path: Path, start: float, seconds: float, bits: int) -> bytes:
        _, picture, _ = self._asked(path)
        if picture is None:
            raise NotPlayable(f"{path.name}: no picture in it")
        part = [*_from(start), "-t", str(seconds), *_input(path)]
        part += ["-map", f"0:{picture['index']}", "-map", "0:a:0?"]
        shape = f"fps={COPY_RATE},{_fitting(COPY_SIDE)}:force_divisible_by=2"
        shown = ["-vf", f"{shape},format=yuv420p", "-b:v", str(bits)]
        shown += ["-maxrate", str(bits), "-bufsize", str(2 * bits)]
        heard = ["-c:a", "aac", "-ar", "44100", "-ac", "1"]
        heard += ["-b:a", str(COPY_SOUND_BITS), "-map_metadata", "-1"]
        with tempfile.TemporaryDirectory(prefix="kohakuterrarium-video-") as folder:
            out = Path(folder) / "copy.mp4"
            for encoder in _ENCODERS:
                how = ["-c:v", *encoder, *shown, *heard, "-f", "mp4", "-y", str(out)]
                try:
                    self._run(path, *part, *how)
                    return out.read_bytes()
                except NotPlayable:
                    if encoder == _ENCODERS[-1]:
                        raise
        raise NotPlayable(path.name)


__all__ = ["ProgramConverter"]
