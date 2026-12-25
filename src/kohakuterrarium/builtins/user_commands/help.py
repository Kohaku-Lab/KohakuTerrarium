"""List available slash commands and interactive keyboard shortcuts."""

import sys

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
    ui_list,
)
from kohakuterrarium.modules.user_command.offered import offered_to

# A key and what it does; a heading has no key, and None is an empty line.
_CLI_KEYS = (
    ("", "Keyboard shortcuts:"),
    None,
    ("Enter", "Submit message"),
    ("Shift+Enter / Ctrl+Enter / Alt+Enter / Ctrl+J", "Insert newline"),
    ("\\ Enter", "Go on in a new line"),
    ("Up / Down", "Move in the input (at its start or end: through the history)"),
    ("Alt+P / Alt+N", "Force prev / next in history"),
    ("Ctrl+R", "Reverse-incremental history search"),
    ("Ctrl+A / Ctrl+E", "Start / end of line"),
    ("Ctrl+W", "Delete previous word"),
    ("Ctrl+K / Ctrl+U", "Cut to end / start of line"),
    ("Ctrl+Y", "Paste what was cut last"),
    None,
    ("Esc", "Interrupt the running creature"),
    ("Ctrl+C", "Clear input, or Ctrl+C again to interrupt"),
    ("Ctrl+D", "Quit"),
    ("Ctrl+L", "Clear the screen"),
    ("Ctrl+O", "Expand/collapse the most recent tool block"),
    ("Ctrl+B", "Send the running tool to background"),
    ("Ctrl+X", "Cancel the most recent backgrounded tool"),
    None,
    ("/", "Open slash-command hint bar (try /model, /help, /exit)"),
    ("@file", "(completer) insert a file reference"),
)
_TUI_KEYS = (
    ("", "TUI shortcuts:"),
    None,
    ("Enter", "Submit message"),
    ("Shift+Enter / Ctrl+Enter / Ctrl+J", "Insert newline"),
    ("F2", "Open module manager"),
    ("F3", "Open model picker"),
    ("F4", "Open Drive panel"),
    ("Esc", "Interrupt, or close a modal"),
    ("Ctrl+C", "Quit"),
    ("Ctrl+L", "Clear the screen"),
)
_CLI_PICKER_KEYS = (
    ("", "Rich CLI model picker (opens on `/model` with no args):"),
    None,
    ("Up / Down", "Move through the models"),
    ("Left / Right", "Switch the variation of the selected row"),
    ("Tab / Shift+Tab", "Go to another group of variations"),
    ("Enter", "Apply the selected model + variations"),
    ("Esc", "Cancel"),
)
_TUI_PICKER_KEYS = (
    ("", "TUI model picker (opens on `/model` with no args or F3):"),
    None,
    ("Ctrl+S", "Apply the selected model + variations"),
    ("Esc", "Cancel"),
)
_PLAIN_KEYS = (
    ("", "Keyboard shortcuts:"),
    None,
    ("Enter", "Submit message"),
    ("Ctrl+C", "Quit"),
    ("Ctrl+Z Enter" if sys.platform == "win32" else "Ctrl+D", "Quit"),
)
EVERY_KEY = (_CLI_KEYS, _TUI_KEYS, _CLI_PICKER_KEYS, _TUI_PICKER_KEYS)
_KEYS_OF = {
    "plain": (_PLAIN_KEYS,),
    "cli": (_CLI_KEYS, _CLI_PICKER_KEYS),
    "tui": (_TUI_KEYS, _TUI_PICKER_KEYS),
}


@register_user_command("help")
class HelpCommand(BaseUserCommand):
    name = "help"
    aliases = ["h", "?"]
    description = "Show available commands"
    layer = CommandLayer.INPUT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        registry = context.extra.get("command_registry", {})
        registry = offered_to(context.agent, registry)

        lines = [say("Available commands:"), ""]
        items = []
        for cmd in registry.values():
            alias_str = ""
            if cmd.aliases:
                listed = ", ".join("/" + a for a in cmd.aliases)
                alias_str = " " + say("(aliases: {names})", names=listed)
            description = say(cmd.description)
            lines.append(f"  /{cmd.name:<12} {description}{alias_str}")
            items.append(
                {
                    "label": f"/{cmd.name}",
                    "description": description,
                    "aliases": [f"/{a}" for a in cmd.aliases],
                    "layer": cmd.layer.value,
                }
            )

        if context.in_terminal:
            surface = getattr(context.input_module, "surface", "")
            for keys in _KEYS_OF.get(surface, EVERY_KEY):
                lines.append("")
                for row in keys:
                    key, text = row or ("", "")
                    text = say(text)
                    lines.append(f"  {key:<17}  {text}" if key else text)

        return UserCommandResult(
            output="\n".join(lines),
            data=ui_list(say("Commands"), items),
        )
