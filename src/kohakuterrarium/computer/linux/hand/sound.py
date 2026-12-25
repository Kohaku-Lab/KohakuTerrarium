"""What the programs of a desk play, from its sound server."""

import subprocess
import tempfile

from kohakuterrarium.computer.sound.takes import CHANNELS, RATE, SoundError

COMMAND = (
    *("parec", "--device=@DEFAULT_MONITOR@", "--format=s16le", f"--rate={RATE}"),
    *(f"--channels={CHANNELS}", "--latency-msec=20", "--client-name=KohakuTerrarium"),
)
READ_BYTES = 1 << 16
END_S = 2.0
OLDER = (
    "this desktop has no program that records sound: it was set up by an older version, "
    "and `sudo apt-get install -y pulseaudio-utils` or a new one brings it"
)


class DeskSound:
    """The ``Source`` of a desk: the end of its sound output that nobody hears."""

    def __init__(self) -> None:
        self._said = tempfile.TemporaryFile()
        try:
            self._program = subprocess.Popen(
                COMMAND,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=self._said,
                bufsize=0,
            )
        except FileNotFoundError:
            self._said.close()
            raise SoundError(OLDER) from None

    def read(self) -> bytes:
        if piece := self._program.stdout.read(READ_BYTES):
            return piece
        self._said.seek(0)
        said = self._said.read().decode("utf-8", "replace").strip()
        raise SoundError(said.rpartition("\n")[2] or "the sound of the desktop ended")

    def close(self) -> None:
        self._program.terminate()
        try:
            self._program.wait(END_S)
        except subprocess.TimeoutExpired:
            self._program.kill()
            self._program.wait()
        self._program.stdout.close()
        self._said.close()
