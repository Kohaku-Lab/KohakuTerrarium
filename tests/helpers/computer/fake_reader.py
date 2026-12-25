"""What reads the words of a screen, without its downloads and its networks."""

import io
import zipfile
from pathlib import Path

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.shared import wheels
from kohakuterrarium.computer.shared.reader import FINDS, READS
from kohakuterrarium.computer.shared.reader_package import ReaderPackage

WHEELS = {
    "cua_driver": ["cua_driver/__init__.py"],
    "onnxruntime": ["onnxruntime/__init__.py"],
    "python_xlib": ["Xlib/__init__.py", "python_xlib-0.dist-info/LICENSE"],
    "six": ["six.py", "six-1.dist-info/LICENSE"],
    "rapidocr": [
        "rapidocr/main.py",
        *(f"rapidocr/models/{name}" for name in (FINDS, READS)),
        "rapidocr-3.dist-info/licenses/LICENSE",
    ],
}
# An onnxruntime that finds nothing in any picture.
RUNTIME = """
import numpy
from types import SimpleNamespace

def disable_telemetry_events():
    pass

class SessionOptions:
    def add_session_config_entry(self, *args):
        pass

class InferenceSession:
    def __init__(self, *args, **values):
        pass

    def get_inputs(self):
        return [SimpleNamespace(name="x")]

    def get_modelmeta(self):
        return SimpleNamespace(custom_metadata_map={"character": "a"})

    def run(self, names, given):
        return [numpy.zeros_like(given["x"][:, :1])]
"""


def serve_wheels(monkeypatch, broken: set[str]) -> None:
    """Packages arrive with empty files; those named in ``broken`` cannot be fetched."""

    async def fetch(url, target, checksum, progress):
        name = url.rpartition("/")[2].partition("-")[0]
        if name in broken:
            raise PlaceUnavailableError(f"could not get {url}")
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as archive:
            for path in WHEELS[name]:
                archive.writestr(path, "")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(packed.getvalue())
        progress(31_000_000)

    monkeypatch.setattr(wheels, "fetch_file", fetch)


def write_package(folder: Path, name: str, code: str) -> None:
    (folder / name).mkdir(parents=True)
    (folder / name / "__init__.py").write_text(code, encoding="utf-8")


def write_reader(package: ReaderPackage) -> None:
    """A reader that is set up and finds nothing."""
    write_package(package.path, "onnxruntime", RUNTIME)
    package.networks.mkdir()
    for name in (FINDS, READS):
        (package.networks / name).write_bytes(b"")
