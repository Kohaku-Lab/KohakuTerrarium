"""Packages laid as pip lays them, in front of those of the test environment."""

from pathlib import Path

import pytest


class Site:
    """A ``site-packages`` folder where packages can be laid and broken."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def lay(self, name: str, version: str = "1.0", needs: str = "", **files) -> None:
        """``files``: size in the record for ``name/<file>.py``; each one has 4 bytes."""
        info = self.folder / f"{name.replace('-', '_')}-{version}.dist-info"
        info.mkdir(parents=True)
        asked = "".join(f"Requires-Dist: {need}\n" for need in needs.split("; and "))
        head = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"
        text = head + (asked if needs else "")
        (info / "METADATA").write_text(text, encoding="utf-8")
        record = [f"{name}/{file}.py,,{size}" for file, size in files.items()]
        (info / "RECORD").write_text("\n".join(record), encoding="utf-8")
        for file in files:
            self.path(f"{name}/{file}.py").write_text("a=1\n", newline="\n")

    def path(self, file: str) -> Path:
        path = self.folder / file
        path.parent.mkdir(parents=True, exist_ok=True)
        return path


@pytest.fixture
def site_folder(tmp_path, monkeypatch) -> Site:
    folder = tmp_path / "site-packages"
    folder.mkdir()
    monkeypatch.syspath_prepend(str(folder))
    return Site(folder)
