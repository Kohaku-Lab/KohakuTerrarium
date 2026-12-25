"""List, enable, disable, or toggle runtime plugins."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.module_words import ModuleWords
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
    ui_select,
)


@register_user_command("plugin")
class PluginCommand(BaseUserCommand):
    name = "plugin"
    aliases = ["plugins"]
    description = "List plugins or toggle enable/disable"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        if not context.agent:
            return UserCommandResult(error=say("There is no creature here."))

        mgr = context.agent.plugins
        if not mgr:
            return UserCommandResult(output=say("No plugins loaded."))

        parts = args.strip().split(maxsplit=1)
        subcmd = parts[0] if parts else ""

        if subcmd == "toggle" and len(parts) > 1:
            name = parts[1].strip()
            if mgr.is_enabled(name):
                mgr.disable(name)
                return UserCommandResult(
                    output=say("Plugin '{name}' disabled.", name=name)
                )
            elif mgr.enable(name):
                await mgr.load_pending()
                return UserCommandResult(
                    output=say("Plugin '{name}' enabled.", name=name)
                )
            else:
                return UserCommandResult(
                    error=say("Plugin not found: {name}", name=name)
                )

        if subcmd == "enable" and len(parts) > 1:
            name = parts[1].strip()
            if mgr.enable(name):
                await mgr.load_pending()
                return UserCommandResult(
                    output=say("Plugin '{name}' enabled.", name=name)
                )
            return UserCommandResult(error=say("Plugin not found: {name}", name=name))

        if subcmd == "disable" and len(parts) > 1:
            name = parts[1].strip()
            if mgr.disable(name):
                return UserCommandResult(
                    output=say("Plugin '{name}' disabled.", name=name)
                )
            return UserCommandResult(error=say("Plugin not found: {name}", name=name))

        plugins = mgr.list_plugins()
        if not plugins:
            return UserCommandResult(output=say("No plugins loaded."))

        lines = []
        options = []
        for p in plugins:
            status = "enabled" if p["enabled"] else "disabled"
            words = ModuleWords({**p, "type": "plugin"}, say.language)
            description = words.about or say("No description")
            lines.append(
                f"{say.enabled(p['enabled'])}  {p['name']:<24} p{p['priority']}  {description}"
            )
            options.append(
                {
                    "value": f"toggle {p['name']}",
                    "label": p["name"],
                    "description": description,
                    "status": status,
                    "priority": p["priority"],
                    "selected": p["enabled"],
                }
            )

        lines.append("")
        lines.append(
            say("Select a plugin to toggle it, or use /plugin enable|disable <name>")
        )
        lines.append(
            say("Tip: /module covers plugins + provider-native tools in one place.")
        )

        return UserCommandResult(
            output="\n".join(lines),
            data=ui_select(
                say("Plugins"),
                options,
                action="plugin",
            ),
        )
