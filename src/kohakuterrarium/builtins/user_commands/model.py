"""List available LLM profiles or switch the focused agent's model."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.tools.media.chosen import can_draw
from kohakuterrarium.builtins.user_commands.model_pictures import WORD, run
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.llm.profiles.access import selectable_entries
from kohakuterrarium.llm.profiles.resolve import list_all
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
    ui_notify,
    ui_select,
)
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.deferred import deferred

_run_keys = deferred("kohakuterrarium.builtins.user_commands.models.keys:run")
# What follows ``/model`` for the keys of its provider.
KEY = "key"


@register_user_command("model")
class ModelCommand(BaseUserCommand):
    name = "model"
    aliases = ["llm"]
    description = "List models or switch: /model [name], for pictures /model pictures"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        if not args:
            return self._list_models(context)
        word, _, rest = args.strip().partition(" ")
        if word == WORD:
            return await run(rest.strip(), context)
        if word == KEY:
            return await _run_keys(rest.strip(), context)
        return self._switch_model(args.strip(), context)

    def _list_models(self, context: UserCommandContext) -> UserCommandResult:
        say = Say.to(context)
        entries = selectable_entries(context.agent, list_all())
        current = ""
        current_identifier = ""
        if context.agent:
            # Canonical identifiers preserve provider and variation selections.
            get_ident = getattr(context.agent, "llm_identifier", None)
            current_identifier = get_ident() if callable(get_ident) else ""
            current = current_identifier or getattr(context.agent.llm, "model", "")
        current_name = current_identifier

        available = [e for e in entries if e.get("available")]
        available.sort(key=lambda e: not e.get("front", True))

        def _identifier(entry: dict) -> str:
            """Return the canonical provider-qualified identifier for an entry."""
            provider = entry.get("provider") or entry.get("login_provider") or ""
            return f"{provider}/{entry['name']}" if provider else entry["name"]

        # Variation selections do not affect which base profile is marked current.
        current_base = (current_name.split("@", 1)[0]) if current_name else ""

        def _is_current(entry: dict) -> bool:
            ident = _identifier(entry)
            if current_base and current_base in {ident, entry["name"]}:
                return True
            return not current_base and entry["model"] == current

        lines = [say("Current model: {name}", name=current), ""]
        if available:
            lines.append(say("Available models:"))
            shown = [e for e in available if e.get("front", True) or _is_current(e)]
            for e in shown:
                marker = " *" if _is_current(e) else ""
                variations = e.get("variation_groups") or {}
                variation_note = ""
                if variations:
                    parts = []
                    for group_name in sorted(variations):
                        options = variations[group_name] or {}
                        parts.append(f"{group_name}={{{'|'.join(options)}}}")
                    variation_note = "  [" + "; ".join(parts) + "]"
                lines.append(
                    f"  {_identifier(e):<36} {e['model']:<35}{variation_note}{marker}"
                )
            if more := len(available) - len(shown):
                command = to_run("kt model list --all")
                lines.append(
                    say(
                        "{count} more. To list all: {command}",
                        count=more,
                        command=command,
                    )
                )
        else:
            lines.append(say("No models with API keys configured."))
            lines.append(say("Run: {command}", command=to_run("kt login <provider>")))
        lines.append("")
        if can_draw(context.agent):
            lines.append(say("The model that draws: /model pictures"))
        if getattr(getattr(context.agent, "llm", None), "keys", None) is not None:
            lines.append(say("The key it uses: /model key"))
        lines.append(
            say(
                "Switch: /model <provider>/<name>  "
                "(e.g. /model codex/gpt-6.2-sol, /model openai/gpt-6.2-sol@reasoning=high)"
            )
        )

        return UserCommandResult(
            output="\n".join(lines),
            data=ui_select(
                say("Switch Model"),
                [
                    {
                        "value": _identifier(e),
                        "label": _identifier(e),
                        "model": e["model"],
                        "provider": e.get("login_provider", ""),
                        "context": f"{e.get('max_context', 0) // 1000}k",
                        "variation_groups": e.get("variation_groups", {}),
                        "selected": _is_current(e),
                    }
                    for e in available
                ],
                current=current,
                action="model",
            ),
        )

    def _switch_model(
        self, name: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        if not context.agent:
            return UserCommandResult(
                error=say("There is no creature here whose model could be switched.")
            )
        try:
            model = context.agent.switch_model(name)
            return UserCommandResult(
                output=say("Switched to: {name}", name=model),
                data=ui_notify(
                    say("Model switched to {name}", name=model), level="success"
                ),
            )
        except ValueError as e:
            return UserCommandResult(error=str(e))
