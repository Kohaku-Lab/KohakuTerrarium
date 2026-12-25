"""How a desk on the user's own Linux plays without anybody hearing it."""

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

# What records, and what makes a sound server of one desk.
RECORDER, SERVER = "parec", "pulseaudio"
# Why there is no sound, for the settings.
NO_SERVER, NO_RECORDER = "sound_server_missing", "sound_recorder_missing"


@dataclass(frozen=True)
class DeskOutput:
    """``way`` is how ``desktop.sh`` brings it about; ``missing`` is why there is none."""

    way: str = ""
    # the sound server of the user, where the desk is one more output of it
    server: str = ""
    missing: str = ""

    def environment(self, run: Path, name: str) -> dict[str, str]:
        """What the programs of the desk and its hand find it with."""
        match self.way:
            case "server":
                return {"KT_SOUND": self.way, "PULSE_SERVER": f"unix:{run / 'sound'}"}
            case "output":
                there = {"PULSE_SERVER": self.server, "PULSE_SINK": name}
                return {"KT_SOUND": self.way, **there}
        return {}


def output_here() -> DeskOutput:
    """The best this computer has: a server for each desk leaves that of the user alone."""
    own = shutil.which(SERVER) is not None
    server = "" if own else _server_of_user()
    if not own and not server:
        return DeskOutput(missing=NO_SERVER)
    if shutil.which(RECORDER) is None:
        return DeskOutput(missing=NO_RECORDER)
    return DeskOutput("output", server) if server else DeskOutput("server")


def _server_of_user() -> str:
    """PulseAudio, or PipeWire in its place; empty where neither runs."""
    if there := os.environ.get("PULSE_SERVER"):
        return there
    if folder := os.environ.get("XDG_RUNTIME_DIR"):
        socket = Path(folder, "pulse", "native")
        if socket.exists():
            return f"unix:{socket}"
    return ""


__all__ = ["DeskOutput", "output_here"]
