"""What a web backend lacks, and the ``kt`` command that gives it."""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.llm.codex.web_search import codex_search_available
from kohakuterrarium.llm.profiles.api_keys import has_api_key
from kohakuterrarium.utils.config_dir import for_reader, to_run


@dataclass(frozen=True)
class Missing:
    """One thing that is not there; ``code`` is its name for a user interface."""

    code: str
    text: str
    command: str

    def __str__(self) -> str:
        return f"{self.text}. Run: {to_run(self.command)}"

    def as_dict(self) -> dict[str, Any]:
        """``folder``: whether the command names the folder of the server by a stand-in."""
        command, hint = for_reader(self.command)
        return {"code": self.code, "command": command, "folder": bool(hint)}


DEEPSEEK_KEY = Missing(
    "deepseek_key",
    "DeepSeek API key is not configured",
    "kt config key set deepseek",
)
CODEX_LOGIN = Missing(
    "codex_login", "Codex subscription is not connected", "kt login codex"
)


def unusable(*, deepseek: tuple[str, ...], codex: tuple[str, ...] = ()) -> dict:
    """The fields of an option's schema that say which of its values cannot be used."""
    missing: dict[str, Missing] = {}
    if not has_api_key("deepseek"):
        missing |= dict.fromkeys(deepseek, DEEPSEEK_KEY)
    if codex and not codex_search_available():
        missing |= dict.fromkeys(codex, CODEX_LOGIN)
    return {
        "disabled_values": {value: str(why) for value, why in missing.items()},
        "disabled_reasons": {value: why.as_dict() for value, why in missing.items()},
    }


__all__ = ["CODEX_LOGIN", "DEEPSEEK_KEY", "Missing", "unusable"]
