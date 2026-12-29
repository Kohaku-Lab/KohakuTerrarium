"""The package that brings what a Gems remembers earlier things with, inside a build."""

import json
import shutil
from pathlib import Path

from kohakuterrarium.packages import locations

_CODE = '''from kohakuterrarium.modules.plugin.base import BasePlugin


class Keeps(BasePlugin):
    """Has the option of the real one that says whose memory it is."""

    name = "agentic_memory"
    copied_to_subagents = False

    def __init__(self, options=None, **kwargs):
        super().__init__()
        self.on_for = []
        # Whether each event it heard of was mere routine.
        self.heard = []
        self.set_options({**kwargs, **(options or {})})

    @classmethod
    def option_schema(cls):
        return {"identity": {"type": "string", "default": "auto"}}

    async def on_event(self, event):
        self.heard.append(bool(event.context.get("routine")))

    async def on_load(self, context):
        self.on_for.append(self.get_options()["identity"])
'''
_MANIFEST = """name: kt-biome
version: 1.0.0
plugins:
  - {name: agentic_memory, module: keeps_earlier_things.plugin, class: Keeps}
"""


def ship_memory(folder: Path, monkeypatch) -> None:
    """From now on this build has a kt-biome that nobody has installed yet."""
    packed, build = folder / "packed", folder / "bundled_packages"
    module = packed / "keeps_earlier_things"
    module.mkdir(parents=True)
    (module / "__init__.py").write_text("", "utf-8")
    (module / "plugin.py").write_text(_CODE, "utf-8")
    (packed / "kohaku.yaml").write_text(_MANIFEST, "utf-8")
    shutil.make_archive(str(build / "kt-biome"), "zip", packed)
    pin = {"repository": "https://example.com/x", "version": "v1.0.0", "commit": "ab"}
    (build / "index.json").write_text(json.dumps({"kt-biome": pin}), "utf-8")
    monkeypatch.setattr(locations, "BUNDLE", build)
