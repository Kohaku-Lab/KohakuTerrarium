"""The models the members of a recipe name."""

from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.session.readonly.models import config_models
from kohakuterrarium.terrarium.config import TerrariumConfig
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def recipe_models(recipe: TerrariumConfig) -> list[str] | None:
    """The model selectors of every member; None when a member cannot be read here.

    Reads the files the members build on (requires blocking).
    """
    members = [*recipe.creatures, *([recipe.root] if recipe.root else [])]
    found: dict[str, None] = {}
    for member in members:
        try:
            config = build_agent_config(
                member.config_data, member.base_dir, place=member.place
            )
        except Exception as exc:
            logger.warning(
                "models of a recipe member not read", recipe=recipe.name, error=str(exc)
            )
            return None
        found |= dict.fromkeys(config_models(pack_agent_config(config)))
    return list(found)


__all__ = ["recipe_models"]
