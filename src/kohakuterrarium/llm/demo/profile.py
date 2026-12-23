"""The model selector of demo mode: ``demo/demo-<language>``, never listed or a default.

A provider that a user named ``demo`` is theirs: its presets come before the script.
"""

from collections.abc import Container

from kohakuterrarium.llm.profiles.types import LLMProfile
from kohakuterrarium.utils.deferred import deferred

language = deferred("kohakuterrarium.llm.demo.script:language")

DEMO = "demo"
_PREFIX = "demo-"


def is_demo(selector: str, presets: Container[tuple[str, str]] = ()) -> bool:
    """Whether ``selector`` names the script and none of ``presets``."""
    provider, _, name = (selector or "").partition("/")
    lang = name.removeprefix(_PREFIX)
    script = provider == DEMO and name == f"{_PREFIX}{lang}" and language(lang) == lang
    return script and (provider, name) not in presets


def demo_selector(lang: str) -> str:
    """The selector of the script in ``lang``."""
    return f"{DEMO}/{_PREFIX}{language(lang)}"


def demo_language(selector: str) -> str:
    """The language a demo selector names."""
    return language(selector.rpartition("/")[2].removeprefix(_PREFIX))


def demo_profile(selector: str) -> LLMProfile:
    """The profile behind a demo selector."""
    name = f"{_PREFIX}{demo_language(selector)}"
    return LLMProfile(name=name, model=DEMO, provider=DEMO, backend_type=DEMO)


__all__ = ["DEMO", "demo_language", "demo_profile", "demo_selector", "is_demo"]
