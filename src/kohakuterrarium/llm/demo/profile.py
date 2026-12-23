"""The model selector of demo mode: ``demo/demo-<language>``, never listed or a default."""

from kohakuterrarium.llm.profiles.types import LLMProfile
from kohakuterrarium.utils.deferred import deferred

language = deferred("kohakuterrarium.llm.demo.script:language")

DEMO = "demo"
_PREFIX = "demo-"


def is_demo(selector: str) -> bool:
    """Whether ``selector`` names the script instead of a model."""
    return (selector or "").partition("/")[0] == DEMO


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
