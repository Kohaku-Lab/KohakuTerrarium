"""Show process environment variables after filtering credential-like keys."""

import os
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)

_CREDENTIAL_SUBSTRINGS = (
    "key",
    "token",
    "secret",
    "password",
    "credential",
)


@register_user_command("env")
class EnvCommand(BaseUserCommand):
    name = "env"
    aliases = ["environment"]
    description = (
        "List process environment variables (credential keys redacted). "
        "Optional substring filter: /env [<filter>]"
    )
    layer = CommandLayer.AGENT
    closed_to_limited = True

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        agent = context.agent
        if agent is None:
            return UserCommandResult(error=say("There is no creature here."))
        needle = (args or "").strip().lower()
        env = _redacted_env()
        if needle:
            env = {k: v for k, v in env.items() if needle in k.lower()}
        if not env:
            return UserCommandResult(
                output=(
                    say("No matching variables.")
                    if needle
                    else say("No environment variables visible.")
                )
            )
        ws = getattr(agent, "workspace", None)
        pwd = ws.get() if ws else os.getcwd()
        lines = [
            say("Working directory: {path}", path=pwd),
            say("Environment ({n} vars):", n=len(env)),
        ]
        for k in sorted(env):
            lines.append(f"  {k}={env[k]}")
        return UserCommandResult(output="\n".join(lines))


def _redacted_env() -> dict[str, Any]:
    """Return environment variables whose names do not indicate credentials."""
    out: dict[str, Any] = {}
    for k, v in os.environ.items():
        lk = k.lower()
        if any(sub in lk for sub in _CREDENTIAL_SUBSTRINGS):
            continue
        out[k] = v
    return out
