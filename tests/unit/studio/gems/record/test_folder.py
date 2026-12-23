"""``studio/gems/record/folder.py`` and ``model.py``: a Gem comes back as it was."""

import json

from kohakuterrarium.studio.gems.record.folder import (
    GemFolder,
)
from kohakuterrarium.studio.gems.record.model import Gem, GemState
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems


def test_a_gem_is_saved_found_and_loaded(tmp_path):
    root = gems_folder(tmp_path / "sessions")
    assert root == tmp_path / "gems"
    assert saved_gems(root) == []
    gem = Gem(
        id="ruby",
        name="Ruby",
        looks_after=["C:/x"],
        settings=GemSettings(rhythm="steady"),
        state=GemState(created=5, follows={"a": "once"}, open_wake={"at": 1}),
    )
    folder = GemFolder(root / "ruby")
    folder.save(gem)
    (root / "stray").mkdir()
    assert saved_gems(root) == [root / "ruby"]
    assert GemFolder(root / "ruby").load() == gem


def test_a_file_of_another_version_or_a_broken_one(tmp_path):
    folder = GemFolder(tmp_path / "ruby")
    folder.save(Gem(id="ruby", name="Ruby"))
    file = tmp_path / "ruby" / "gem.json"
    saved = json.loads(file.read_text(encoding="utf-8"))
    saved["new"], saved["state"]["new"], saved["settings"] = 1, 1, None
    file.write_text(json.dumps(saved), encoding="utf-8")
    assert folder.load() == Gem(id="ruby", name="Ruby")
    file.write_text("{", encoding="utf-8")
    assert folder.load() is None


def test_delete_leaves_nothing(tmp_path):
    folder = GemFolder(tmp_path / "ruby")
    folder.save(Gem(id="ruby", name="Ruby"))
    folder.diary.append({"x": 1})
    folder.lock.acquire()
    folder.lock.release()
    folder.delete()
    assert not (tmp_path / "ruby").exists()
