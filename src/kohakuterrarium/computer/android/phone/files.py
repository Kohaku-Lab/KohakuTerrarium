"""The files of virtual phones: a prepared one, and a copy of it for every desk."""

import json
import os
import shutil
from contextlib import suppress
from dataclasses import asdict, dataclass
from pathlib import Path

from kohakuterrarium.computer.android.sdk.packages import ANDROID, Host

BASE = "kt-base"
WIDTH, HEIGHT, DENSITY = 720, 1600, 280
MEMORY_MB, PROCESSORS, STORAGE = 2048, 4, "8G"
SAVED = "snapshots/default_boot"
ABOUT = "kohakuterrarium.json"
# Text files that hold the name of the phone or its paths.
_NAMED = (
    "config.ini",
    "hardware-qemu.ini",
    "emu-launch-params.txt",
    f"{SAVED}/hardware.ini",
)
_LEFT_BEHIND = shutil.ignore_patterns("*.lock", "tmpAdbCmds", ABOUT)


@dataclass(frozen=True)
class About:
    """What is written beside a phone: whose it is, and how it was made."""

    session: str = ""
    creature: str = ""
    drawing: str = ""


class PhoneFiles:
    """The folder with every phone of this KohakuTerrarium. All of it blocks."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def path(self, name: str) -> Path:
        return self.folder / f"{name}.avd"

    def exists(self, name: str) -> bool:
        return self._entry(name).is_file()

    def names(self) -> list[str]:
        """The phones of desks; the prepared one is none of them."""
        found = (entry.stem for entry in self.folder.glob("*.ini"))
        return sorted(name for name in found if name != BASE)

    def make_base(self, host: Host) -> None:
        """Write a new phone that has never run."""
        self.remove(BASE)
        self.path(BASE).mkdir(parents=True)
        (self.path(BASE) / "config.ini").write_text(_config(host), encoding="utf-8")
        self._enter(BASE)

    def copy_base(self, name: str) -> None:
        """Make the phone ``name``, which wakes where the prepared one fell asleep."""
        self.remove(name)
        target = self.path(name)
        shutil.copytree(self.path(BASE), target, ignore=_LEFT_BEHIND)
        for part in _NAMED:
            path = target / part
            if path.is_file():
                text = path.read_text("utf-8")
                path.write_text(text.replace(BASE, name), encoding="utf-8")
        self._enter(name)

    def about(self, name: str) -> About:
        try:
            raw = json.loads((self.path(name) / ABOUT).read_text("utf-8"))
        except (OSError, ValueError):
            return About()
        return About(**{key: raw[key] for key in asdict(About()) if key in raw})

    def write_about(self, name: str, about: About) -> None:
        path = self.path(name) / ABOUT
        path.write_text(json.dumps(asdict(about)), encoding="utf-8")

    def made(self, name: str) -> float:
        """When the phone was made, in seconds since 1970."""
        return (self.path(name) / ABOUT).stat().st_mtime

    def size(self, name: str) -> int:
        return sum(
            os.stat(os.path.join(folder, file)).st_size
            for folder, _, files in os.walk(self.path(name))
            for file in files
        )

    def remove(self, name: str) -> None:
        self._entry(name).unlink(missing_ok=True)
        if self.path(name).exists():
            shutil.rmtree(self.path(name))
        for log in self.folder.glob("*.log"):
            if not self.exists(log.stem):
                # a helper of the emulator keeps it open for some seconds
                with suppress(OSError):
                    log.unlink()

    def _entry(self, name: str) -> Path:
        return self.folder / f"{name}.ini"

    def _enter(self, name: str) -> None:
        """Make the phone known; without this a half copied one does not count."""
        self._entry(name).write_text(
            f"avd.ini.encoding=UTF-8\npath={self.path(name)}\ntarget={ANDROID}\n",
            encoding="utf-8",
        )


def _config(host: Host) -> str:
    processor = "arm64" if host.processor == "aarch64" else "x86_64"
    values = {
        "avd.ini.encoding": "UTF-8",
        "AvdId": BASE,
        "abi.type": host.image_kind,
        "hw.cpu.arch": processor,
        "hw.cpu.ncore": PROCESSORS,
        "hw.ramSize": MEMORY_MB,
        "disk.dataPartition.size": STORAGE,
        "image.sysdir.1": f"{host.image_folder}/",
        "tag.id": "default",
        "hw.lcd.width": WIDTH,
        "hw.lcd.height": HEIGHT,
        "hw.lcd.density": DENSITY,
        "hw.keyboard": "yes",
        "hw.mainKeys": "no",
        "hw.gpu.enabled": "yes",
        "hw.gpu.mode": "auto",
        "hw.audioInput": "no",
        "hw.audioOutput": "no",
        "hw.camera.back": "none",
        "hw.camera.front": "none",
        "showDeviceFrame": "no",
    }
    return "".join(f"{name}={value}\n" for name, value in values.items())
