"""What the terminals call the place a tool comes from (``modules/tool/origin.py``)."""

from collections.abc import Callable

# In the order zh-TW, zh-CN, ja, ko, de.
WORDS: dict[str, tuple[str, ...]] = {
    "builtin": ("內建", "内置", "組み込み", "내장", "eingebaut"),
    "runtime": (
        "執行時加入",
        "运行时加入",
        "実行時に追加",
        "실행 중 추가",
        "zur Laufzeit",
    ),
    "package:{name}": (
        "套件 {name}",
        "扩展包 {name}",
        "パッケージ {name}",
        "패키지 {name}",
        "Paket {name}",
    ),
    "custom:{name}": (
        "{name} 自己的",
        "{name} 自己的",
        "{name} のもの",
        "{name} 자체",
        "eigenes von {name}",
    ),
    "plugin:{name}": (
        "外掛 {name}",
        "插件 {name}",
        "プラグイン {name}",
        "플러그인 {name}",
        "Plugin {name}",
    ),
    "mcp:{name}": (
        "MCP {name}",
        "MCP {name}",
        "MCP {name}",
        "MCP {name}",
        "MCP {name}",
    ),
}


def said_origin(module: dict, say: Callable[..., str]) -> str:
    """The place the tool of an inventory row comes from; empty when it has none."""
    origin = module.get("origin")
    if not isinstance(origin, dict):
        return ""
    label, name = origin.get("label", ""), origin.get("name", "")
    sentence = f"{origin.get('kind', '')}:{{name}}" if name else label
    return say(sentence, name=name) if sentence in WORDS else label


def words(nth: int) -> dict[str, str]:
    """The sentences in the ``nth`` language."""
    return {english: translated[nth] for english, translated in WORDS.items()}


__all__ = ["WORDS", "said_origin", "words"]
