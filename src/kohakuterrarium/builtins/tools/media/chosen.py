"""Which picture model one creature uses, whose choice that is, and changing it."""

from typing import Any

from kohakuterrarium.llm.cost import identity
from kohakuterrarium.llm.pictures.choice import (
    CREATURE_DECIDES,
    choice_for,
    get_last_pictures,
    get_picture_model,
    resolve,
    selector_for,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TOOL = "image_gen"
# Where a value comes from: this conversation, the creature's config, Settings, or
# nobody chose it.
HERE, CREATURE, SETTINGS, NOBODY = "here", "creature", "settings", "nobody"


def can_draw(agent: Any) -> bool:
    """Whether the creature has the picture tool, and it is on."""
    registry = getattr(agent, "registry", None)
    if registry is None or getattr(agent, "tool_options", None) is None:
        return False
    tool = registry.get_tool(TOOL)
    local = tool is not None and not getattr(tool, "is_provider_native", False)
    return local and registry.is_tool_enabled(TOOL)


async def pictures_of(
    agent: Any, settings: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Whether it ``has`` the tool, its ``model`` with ``name``, ``works`` and ``whose``
    choice it is, and ``last_pictures`` with ``last_whose``. The model is empty while
    nobody chose one and no service that draws is signed in or has a key.

    ``settings`` are ``model`` and ``last_pictures`` of the host, else those of here.
    """
    if not can_draw(agent):
        return {"has": False}
    if settings is None:
        settings = {"model": get_picture_model(), "last_pictures": get_last_pictures()}
    here = agent.tool_options.set_here(TOOL)
    configured = agent.tool_options.configured(TOOL)
    asked = here.get("model") or configured.get("model") or ""
    own_provider = identity(agent.llm)[0]
    named = asked or settings["model"]
    model = {"model": named, "name": named, "works": False, "references": 0}
    try:
        if name := await selector_for(asked, own_provider):
            chosen = resolve(name, own_provider)
            model = {
                "model": chosen.selector,
                "name": chosen.name,
                "works": chosen.available,
                "references": chosen.can.references,
            }
    except ValueError as exc:
        logger.debug("model for pictures not known", model=named, error=str(exc))
    if here.get("model"):
        whose = HERE
    elif asked:
        whose = CREATURE
    else:
        whose = SETTINGS if settings["model"] else NOBODY
    last, last_whose = settings["last_pictures"], SETTINGS
    if last == CREATURE_DECIDES:
        last_whose = NOBODY
    if configured.get("last_pictures") is not None:
        last, last_whose = configured["last_pictures"], CREATURE
    if "last_pictures" in here:
        last, last_whose = here["last_pictures"], HERE
    return {
        "has": True,
        **model,
        "whose": whose,
        "last_pictures": last,
        "last_whose": last_whose,
    }


async def choose_pictures(agent: Any, changes: dict[str, Any]) -> None:
    """Set ``model`` and ``last_pictures`` for this conversation, as far as given; None
    follows what is said elsewhere. Raises ``ValueError`` for what is none."""
    if not can_draw(agent):
        raise ValueError(f"{agent.config.name} has no tool for pictures")
    changes = {k: changes[k] for k in ("model", "last_pictures") if k in changes}
    if changes.get("model"):
        chosen = await choice_for(str(changes["model"]), identity(agent.llm)[0])
        changes["model"] = chosen.selector
    if changes:
        # An empty mapping would reset every option of the tool.
        agent.tool_options.set(TOOL, changes)


__all__ = ["can_draw", "choose_pictures", "pictures_of"]
