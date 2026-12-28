"""The system prompt KT offers a harness.

It stays the same text for as long as the harness works with it: what changes in
between comes in front of the next input, and ``system_prompt_changed`` brings a new
prompt once it is built anew.

Included: the creature's rendered ``system.md`` (or a prompt set with
``update_system_prompt(replace=True)``), the ``## Presenting your answer``
section when a plugin contributes one (harness text goes through KT's
renderers), the owner-managed sections (group and MCP context) when the
creature declares ``tools`` (they describe tool-mediated surfaces), and every
``update_system_prompt`` append. Never included: KT's tool inventory, tool
documentation, calling syntax, output-format or execution-model sections.
"""

from pathlib import Path
from typing import Any

from kohakuterrarium.core.shown_name import created_name
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.prompt.presentation import build_presentation_section
from kohakuterrarium.prompt.sections import BASE, MANAGED, WHOLE, Section
from kohakuterrarium.prompt.template import render_template_safe


class HostPromptMixin:
    """``system_prompt`` and ``begins_anew``."""

    creature: Any

    def system_prompt(self) -> str:
        """The prompt for the harness; see the module docstring for its parts."""
        return self.creature.harness_prompt()

    def begins_anew(self) -> None:
        """The harness cannot go on with its conversation and begins a new one.

        Call it before the harness takes ``system_prompt()`` for that: the user is told,
        and the prompt and the notes in memory are given again.
        """
        self.creature.conversation_lost()

    def prompt_sections(self) -> list[Section]:
        """The parts of the prompt as they hold now."""
        creature = self.creature
        override = getattr(creature, "_system_prompt_override", None)
        working_dir = str(getattr(creature.executor, "_working_dir", "") or "")
        model = getattr(creature.llm, "model", "")
        if override is not None:
            parts = [Section(WHOLE, override)]
        else:
            base = render_template_safe(
                creature.config.system_prompt or "",
                agent_name=created_name(creature),
                creature_name=created_name(creature),
                pwd=working_dir,
                model=model,
            )
            anywhere = base.replace(working_dir, "") if working_dir else base
            parts = [Section(BASE, base, same_as=anywhere)]
            presentation = build_presentation_section(
                creature.plugins,
                PluginContext(
                    agent_name=created_name(creature),
                    working_dir=Path(working_dir or "."),
                    model=model,
                    _host_agent=creature,
                ),
            )
            if presentation:
                parts.append(Section("presentation", presentation))
        return parts + [
            part
            for part in creature.added_sections()
            if self.supports("tools") or not part.key.startswith(MANAGED)
        ]
