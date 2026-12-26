"""``studio/gems/record/folder.py`` and ``model.py``: a Gem comes back as it was."""

import json

from kohakuterrarium.studio.gems.record.folder import GemFolder
from kohakuterrarium.studio.gems.record.model import Gem, GemState
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems


def test_a_gem_is_found_and_loaded_also_from_the_file_of_another_version(tmp_path):
    root = gems_folder(tmp_path / "sessions")
    assert root == tmp_path / "gems", "where those of earlier versions are"
    assert saved_gems(root) == []
    gem = Gem(
        id="ruby",
        name="Ruby",
        looks_after=["C:/x"],
        settings=GemSettings(rhythm="steady"),
        state=GemState(created=5, follows={"a": "once"}, open_wake={"at": 1}),
    )
    folder, file = GemFolder(root / "ruby"), root / "ruby" / "gem.json"
    folder.save(gem)
    (root / "stray").mkdir()
    assert saved_gems(root) == [root / "ruby"]
    assert folder.load() == gem

    saved = json.loads(file.read_text(encoding="utf-8"))
    saved["new"], saved["state"]["new"], saved["settings"] = 1, 1, None
    file.write_text(json.dumps(saved), encoding="utf-8")
    gem.settings = GemSettings()
    assert folder.load() == gem
    file.write_text("{", encoding="utf-8")
    assert folder.load() is None
