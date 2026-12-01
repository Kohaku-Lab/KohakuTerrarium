"""The system prompt KT offers a harness.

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

from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.prompt.presentation import build_presentation_section
from kohakuterrarium.prompt.template import render_template_safe


class HostPromptMixin:
    """``system_prompt``."""

    creature: Any

    def system_prompt(self) -> str:
        """The prompt for the harness; see the module docstring for its parts."""
        creature = self.creature
        override = getattr(creature, "_system_prompt_override", None)
        working_dir = str(getattr(creature.executor, "_working_dir", "") or "")
        model = getattr(creature.llm, "model", "")
        if override is not None:
            parts = [override]
        else:
            parts = [
                render_template_safe(
                    creature.config.system_prompt or "",
                    agent_name=creature.config.name,
                    creature_name=creature.config.name,
                    pwd=working_dir,
                    model=model,
                )
            ]
            presentation = build_presentation_section(
                creature.plugins,
                PluginContext(
                    agent_name=creature.config.name,
                    working_dir=Path(working_dir or "."),
                    model=model,
                    _host_agent=creature,
                ),
            )
            if presentation:
                parts.append(presentation)
        if self.supports("tools"):
            parts.extend(getattr(creature, "_managed_prompt_sections", {}).values())
        parts.extend(getattr(creature, "_system_prompt_appends", []))
        return "\n\n".join(part.strip() for part in parts if part and part.strip())
