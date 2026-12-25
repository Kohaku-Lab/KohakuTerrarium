"""A creature that is not ready before somebody says so."""

from pathlib import Path

_PLUGIN = """import asyncio
from pathlib import Path

from kohakuterrarium.modules.plugin.base import BasePlugin

HERE = Path({folder!r})


class Slow(BasePlugin):
    name = "slow"

    async def on_load(self, context):
        (HERE / "loading").touch()
        while (HERE / "hold").exists():
            await asyncio.sleep(0.05)
"""


class SlowCreature:
    """The config of a creature whose start stops halfway while it is held."""

    def __init__(self, folder: Path, name: str) -> None:
        self.folder = folder
        folder.mkdir()
        # A machine that gets the config sent watches the same folder.
        code = _PLUGIN.replace("{folder!r}", repr(folder.as_posix()))
        (folder / "slow.py").write_text(code, encoding="utf-8")
        plugin = (folder / "slow.py").as_posix()
        (folder / "config.yaml").write_text(
            f"name: {name}\nsystem_prompt: You help.\ntool_format: bracket\n"
            f'plugins: [{{name: slow, type: custom, module: "{plugin}", class: Slow}}]\n',
            encoding="utf-8",
        )
        self.hold()

    def hold(self) -> None:
        """Have the next start stop halfway."""
        (self.folder / "loading").unlink(missing_ok=True)
        (self.folder / "hold").touch()

    def is_halfway(self) -> bool:
        return (self.folder / "loading").exists()

    def let_go(self) -> None:
        (self.folder / "hold").unlink()
