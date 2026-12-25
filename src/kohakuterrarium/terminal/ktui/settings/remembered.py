"""Remembered ktui preferences, stored as ``ktui.json`` in KT's config directory.

Every change made in the UI (``/theme``, ``/renderer``) is saved at once; command-line flags
override the file for one run without writing it.
"""

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any


from kohakuterrarium.terminal.ktui.frame.ground import AUTO
from kohakuterrarium.terminal.ktui.frame.look import CHOICES
from kohakuterrarium.terminal.ktui.view.calls.runs import BATCH_SIZE
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import write_json
from kohakuterrarium.utils.file.computer import computer_refusal
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.switches import RENDERER
from kohakuterrarium.utils.wording.language import LANGUAGES as OFFERED
from kohakuterrarium.utils.wording.language import prefer

logger = get_logger(__name__)

RENDERERS = RENDERER.choices
VERBOSITY = ("low", "medium", "high")
# attention switches and their defaults
ATTENTION = {
    "title": True,
    "notify_waiting": True,
    "notify_done": True,
    "bell": True,
}
# auto: OSC 8 hyperlinks on a terminal; text writes "name (url)" for terminals that drop OSC 8
LINKS = ("auto", "osc8", "text")
# auto: the language of the computer
LANGUAGES = ("auto", *OFFERED)


@dataclass
class KtuiConfig:
    """``renderer``: inline, hybrid (inline chat, full-screen panels) or fullscreen."""

    renderer: str = "hybrid"
    theme: str = AUTO
    verbosity: str = "medium"
    links: str = "auto"
    language: str = "auto"
    # whether the picture of a creature is shown
    pictures: bool = True
    # full-screen panels ("rail", "side"): {"width": int, "collapsed": bool}
    panes: dict = field(default_factory=dict)
    # attention, as the web's notification settings: the terminal title follows the
    # session; a notification and a bell while the window is away (waiting / finished)
    attention: dict = field(default_factory=lambda: dict(ATTENTION))
    # when each value was set that ktui took over from the user's other screens
    taken: dict = field(default_factory=dict)

    @staticmethod
    def default_path() -> Path:
        return config_dir() / "ktui.json"

    @classmethod
    def load(cls, path: Path | None = None) -> "KtuiConfig":
        """The saved preferences; defaults for a missing, unreadable or invalid file."""
        target = path or cls.default_path()
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls()
        except (OSError, ValueError) as exc:
            logger.warning("ktui config unreadable", path=str(target), error=str(exc))
            return cls()

        known = {f.name for f in fields(cls)}
        values = raw if isinstance(raw, dict) else {}
        config = cls(**{k: v for k, v in values.items() if k in known})
        return config.normalized()

    def speak(self) -> None:
        """Everything this process says is in the chosen language from now on."""
        prefer(self.language)

    @property
    def calls(self) -> dict[str, Any]:
        """How tool calls are drawn: folded, and how many make a batch."""
        high = self.verbosity == "high"
        return {"collapse_tools": not high, "batch_size": 0 if high else BATCH_SIZE}

    def normalized(self) -> "KtuiConfig":
        """Replaces unknown choices with the defaults."""
        if self.renderer not in RENDERERS:
            self.renderer = "hybrid"
        if self.theme not in CHOICES:
            self.theme = AUTO
        if self.verbosity not in VERBOSITY:
            self.verbosity = "medium"
        if self.links not in LINKS:
            self.links = "auto"
        if self.language not in LANGUAGES:
            self.language = "auto"
        self.pictures = self.pictures is not False
        given = self.attention if isinstance(self.attention, dict) else {}
        self.attention = {k: bool(given.get(k, v)) for k, v in ATTENTION.items()}
        if not isinstance(self.taken, dict):
            self.taken = {}
        if not isinstance(self.panes, dict):
            self.panes = {}
        self.panes = {
            name: {
                "width": (
                    int(p.get("width", 0)) if str(p.get("width", "")).isdigit() else 0
                ),
                "collapsed": bool(p.get("collapsed", False)),
            }
            for name, p in self.panes.items()
            if isinstance(p, dict)
        }
        return self

    # Who hears that the settings could not be saved, and whether that still holds.
    on_unsaved = None
    _unsaved = False

    def save(self, path: Path | None = None) -> None:
        """Writes the file atomically; ``on_unsaved`` hears once why it does not work."""
        target = path or self.default_path()
        try:
            write_json(target, asdict(self))
            self._unsaved = False
        except OSError as exc:
            logger.warning("ktui config not saved", path=str(target), error=str(exc))
            told, self._unsaved = self._unsaved, True
            if self.on_unsaved is not None and not told:
                self.on_unsaved(computer_refusal(exc, target) or exc)
