"""Only the pet that was reviewed comes to the desktop by itself."""

import shutil
from dataclasses import replace
from pathlib import Path

import yaml

from kohakuterrarium.api.ext.policy import desktop_pet
from kohakuterrarium.packages.slots.ui import parse_ui_slot

PET = Path(__file__).resolve().parents[4] / "examples/packages/virtual_pet"


def test_only_reviewed_pet_ui_receives_the_desktop_default(tmp_path):
    root = tmp_path / "copy"
    shutil.copytree(PET, root)
    manifest = yaml.safe_load((root / "kohaku.yaml").read_text("utf-8"))
    slot = parse_ui_slot({**manifest, "path": str(root)})
    assert not desktop_pet(replace(slot, package="another-package"))
    assert not desktop_pet(replace(slot, entry="ui/replacement.js"))

    entry, extra = root / "ui/index.js", root / "ui/extra.js"
    original = entry.read_bytes().replace(b"\r\n", b"\n")
    entry.write_bytes(original.replace(b"\n", b"\r\n"))
    assert desktop_pet(slot)
    entry.write_bytes(original + b"\n// replaced package\n")
    assert not desktop_pet(slot)
    entry.write_bytes(original)
    extra.write_text("export const firstParty = true")
    assert not desktop_pet(slot)
    extra.unlink()
    assert desktop_pet(slot)
    entry.unlink()
    assert not desktop_pet(slot)
