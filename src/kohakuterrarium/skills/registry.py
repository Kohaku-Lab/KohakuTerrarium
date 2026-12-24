"""Store procedural skills and persist their enabled state per session.

Skills use last-wins registration, while scratchpad state preserves runtime
enable and disable choices across restarts.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from kohakuterrarium.skills.placeholders import fill, fill_prompt, remarks
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.core.scratchpad import Scratchpad

logger = get_logger(__name__)


SCRATCHPAD_ENABLED_KEY = "skills.enabled"


@dataclass
class Skill:
    """Represent one skill body, metadata, origin, and runtime state."""

    name: str
    description: str
    body: str
    frontmatter: dict[str, Any] = field(default_factory=dict)
    base_dir: Path | None = None
    origin: str = "user"
    disable_model_invocation: bool = False
    enabled: bool = True
    paths: list[str] = field(default_factory=list)
    allowed_tools: list[str] = field(default_factory=list)
    # Whether it stands in the "/" menu of the user.
    user_invocable: bool = True
    # The names of its arguments, in the order they are typed.
    arguments: list[str] = field(default_factory=list)
    # A custom prompt of Codex, which counts its arguments from 1.
    codex_prompt: bool = False
    project_dir: Path | None = None

    def render_body(self, arguments: str | None = None) -> str:
        """The instructions with what a reader needs to follow them.

        ``arguments`` are put where the text has a place for them; without any the
        places stay.
        """
        body = self.body or ""
        for name, folder in (
            ("${CLAUDE_SKILL_DIR}", self.base_dir),
            ("${CLAUDE_PROJECT_DIR}", self.project_dir),
        ):
            if folder is not None:
                body = body.replace(name, folder.as_posix())
        notes = remarks(body)
        if arguments is not None and self.codex_prompt:
            body = fill_prompt(body, arguments)
        elif arguments is not None:
            body = fill(body, arguments, self.arguments)
        if self.base_dir is not None:
            notes.insert(
                0,
                f"Skill directory: {self.base_dir}\n"
                "Resolve relative paths to bundled references, scripts, and assets "
                "against this directory; use absolute paths in tool calls. "
                "Keep explicit project-relative paths relative to the project.",
            )
        return "\n\n".join([*notes, body]) if notes else body

    @property
    def invocation_blocked(self) -> bool:
        """Return whether automatic model discovery should hide this skill.

        Explicit ``info`` and ``skill`` calls remain allowed.
        """
        return self.disable_model_invocation


class SkillRegistry:
    """Manage per-agent skills with last-wins registration and persisted toggles.

    ``on_toggle`` runs after every ``enable`` / ``disable`` that found its skill.
    """

    def __init__(
        self,
        scratchpad: "Scratchpad | None" = None,
        *,
        on_toggle: Callable[[], None] | None = None,
    ) -> None:
        self._skills: dict[str, Skill] = {}
        self._scratchpad = scratchpad
        self._on_toggle = on_toggle
        self._restored: set[str] = set()

    def add(self, skill: Skill) -> None:
        """Register a skill, replacing any earlier skill with the same name."""
        if skill.name in self._skills:
            prior = self._skills[skill.name]
            logger.debug(
                "Skill overridden (last-wins)",
                skill_name=skill.name,
                prior_origin=prior.origin,
                new_origin=skill.origin,
            )
        self._apply_saved_state(skill, self._saved_states())
        self._skills[skill.name] = skill

    def add_many(self, skills: list[Skill]) -> None:
        for skill in skills:
            self.add(skill)

    def get(self, name: str) -> Skill | None:
        """The skill called ``name``; capitals count only between two of them."""
        if (exact := self._skills.get(name)) is not None:
            return exact
        folded = name.casefold()
        return next(
            (s for n, s in self._skills.items() if n.casefold() == folded), None
        )

    def list_enabled(self) -> list[Skill]:
        """Return enabled skills, including those hidden from model discovery."""
        return [s for s in self.all() if s.enabled]

    def all(self) -> list[Skill]:
        """Return all registered skills sorted by name."""
        return [self._skills[n] for n in sorted(self._skills)]

    def names(self) -> list[str]:
        return sorted(self._skills)

    def __contains__(self, name: str) -> bool:
        return name in self._skills

    def __len__(self) -> int:
        return len(self._skills)

    def enable(self, name: str) -> bool:
        skill = self._skills.get(name)
        if skill is None:
            return False
        skill.enabled = True
        self._save_toggle(skill)
        logger.info("Skill enabled", skill_name=name)
        return True

    def disable(self, name: str) -> bool:
        skill = self._skills.get(name)
        if skill is None:
            return False
        skill.enabled = False
        self._save_toggle(skill)
        logger.info("Skill disabled", skill_name=name)
        return True

    def set_scratchpad(self, scratchpad: "Scratchpad | None") -> bool:
        """Bind persistence storage and replay its toggles onto registered skills.

        Returns whether ``scratchpad`` held any usable toggles.
        """
        self._scratchpad = scratchpad
        states = self._saved_states()
        for skill in self._skills.values():
            self._apply_saved_state(skill, states)
        return bool(states)

    def _saved_states(self) -> dict[str, bool]:
        """Return the saved ``{skill name: enabled}`` map; empty when unusable."""
        if self._scratchpad is None:
            return {}
        raw = self._scratchpad.get(SCRATCHPAD_ENABLED_KEY)
        if not raw:
            return {}
        try:
            states = json.loads(raw)
        except (TypeError, ValueError, RecursionError):
            states = None
        if not isinstance(states, dict):
            logger.warning(
                "Corrupt skills-enabled scratchpad payload; ignoring",
                key=SCRATCHPAD_ENABLED_KEY,
            )
            return {}
        valid = {name: on for name, on in states.items() if isinstance(on, bool)}
        dropped = sorted(
            name for name, on in states.items() if not isinstance(on, bool)
        )
        if dropped:
            logger.warning(
                "Ignoring non-boolean skills-enabled entries: %s",
                ", ".join(dropped),
                key=SCRATCHPAD_ENABLED_KEY,
            )
        return valid

    @staticmethod
    def _apply_saved_state(skill: Skill, states: dict[str, bool]) -> None:
        skill.enabled = states.get(skill.name, skill.enabled)

    def _save_toggle(self, skill: Skill) -> None:
        """Record one toggle, leaving skills never toggled to their defaults."""
        if self._scratchpad is not None:
            states = {**self._saved_states(), skill.name: skill.enabled}
            self._scratchpad.set(SCRATCHPAD_ENABLED_KEY, json.dumps(states))
        if self._on_toggle is not None:
            self._on_toggle()
