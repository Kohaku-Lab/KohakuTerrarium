"""List, inspect, enable, disable, or toggle procedural skills."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
    ui_notify,
    ui_select,
)
from kohakuterrarium.skills import SkillRegistry


def _get_registry(context: UserCommandContext) -> SkillRegistry | None:
    agent = context.agent
    if agent is None:
        return None
    return getattr(agent, "skills", None)


@register_user_command("skill")
class SkillUserCommand(BaseUserCommand):
    name = "skill"
    aliases = ["skills"]
    description = "List / enable / disable / show procedural skills"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        registry = _get_registry(context)
        if registry is None:
            return UserCommandResult(error=say("No skill registry on this creature."))

        parts = args.strip().split(None, 1)
        sub = parts[0].lower() if parts else ""
        rest = parts[1].strip() if len(parts) > 1 else ""

        if sub in ("", "list"):
            return self._list(say, registry)
        if sub == "enable":
            return self._toggle(say, registry, rest, enable=True)
        if sub == "disable":
            return self._toggle(say, registry, rest, enable=False)
        if sub == "toggle":
            return self._toggle(say, registry, rest, enable=None)
        if sub == "show":
            return self._show(say, registry, rest)

        return UserCommandResult(
            error=say(
                "Unknown /skill subcommand: {name!r}. "
                "Use list / enable / disable / toggle / show.",
                name=sub,
            )
        )

    def _list(self, say: Say, registry: SkillRegistry) -> UserCommandResult:
        skills = registry.all()
        if not skills:
            return UserCommandResult(
                output=say(
                    "No procedural skills discovered.\n"
                    "Drop a SKILL.md under .kt/skills/<name>/ or "
                    "~/.kohakuterrarium/skills/<name>/ to get started."
                )
            )
        lines = []
        options = []
        for s in skills:
            status = "enabled" if s.enabled else "disabled"
            hidden = " " + say("(hidden)") if s.invocation_blocked else ""
            desc_lines = (s.description or "").splitlines()
            desc = desc_lines[0][:120] if desc_lines else ""
            lines.append(
                f"{say.enabled(s.enabled)}{hidden:>9}  "
                f"{s.name:<24} [{s.origin}]  {desc}"
            )
            options.append(
                {
                    "value": f"toggle {s.name}",
                    "label": s.name,
                    "description": desc,
                    "status": status,
                    "origin": s.origin,
                    "selected": s.enabled,
                }
            )
        lines.append("")
        lines.append(
            say(
                "Toggle with /skill enable|disable|toggle <name>. "
                "Show body with /skill show <name>."
            )
        )
        return UserCommandResult(
            output="\n".join(lines),
            data=ui_select(say("Skills"), options, action="skill"),
        )

    def _toggle(
        self, say: Say, registry: SkillRegistry, name: str, *, enable: bool | None
    ) -> UserCommandResult:
        if not name:
            return UserCommandResult(error=say.usage("/skill enable|disable <name>"))
        skill = registry.get(name)
        if skill is None:
            return UserCommandResult(error=say("Unknown skill: {name}", name=name))
        if enable is None:
            enable = not skill.enabled
        ok = registry.enable(name) if enable else registry.disable(name)
        if not ok:
            return UserCommandResult(error=say("Unknown skill: {name}", name=name))
        done = "Skill '{name}' enabled." if enable else "Skill '{name}' disabled."
        said = say(done, name=name)
        return UserCommandResult(
            output=said,
            data=ui_notify(said, level="success"),
        )

    def _show(self, say: Say, registry: SkillRegistry, name: str) -> UserCommandResult:
        if not name:
            return UserCommandResult(error=say.usage("/skill show <name>"))
        skill = registry.get(name)
        if skill is None:
            return UserCommandResult(error=say("Unknown skill: {name}", name=name))
        facts = [
            ("Origin", skill.origin),
            ("Enabled", say("yes" if skill.enabled else "no")),
            ("Description", skill.description),
            ("Paths", ", ".join(skill.paths or ())),
            ("Allowed tools", ", ".join(skill.allowed_tools or ())),
        ]
        header = f"# {skill.name}\n" + "".join(
            f"{say(fact)}: {text}\n" for fact, text in facts if text
        )
        body = skill.render_body() or say("(empty body)")
        return UserCommandResult(output=header + "\n" + body)
