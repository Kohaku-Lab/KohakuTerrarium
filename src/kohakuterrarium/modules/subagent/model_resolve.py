"""Sub-agent LLM resolution.

Selectors may name a full profile or a raw model ID on the parent provider.
"""

from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.bootstrap.llm import _create_from_profile
from kohakuterrarium.llm.base import LLMProvider, fork_llm
from kohakuterrarium.llm.presets.store import get_subagent_models
from kohakuterrarium.llm.profiles.resolve import (
    get_profile,
    missing_provider,
    unresolved_model,
)
from kohakuterrarium.llm.profiles.types import model_identity_for
from kohakuterrarium.llm.profiles.variations import parse_variation_selector
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.modules.subagent.config import SubAgentConfig

logger = get_logger(__name__)


_INHERIT_PARENT_SENTINELS: frozenset[str] = frozenset({"default", "inherit", "parent"})
_NAMED_DEFAULT_SENTINELS: frozenset[str] = frozenset(
    {"subagent-default", "subagent_default"}
)


async def release_forked_llm(llm: LLMProvider) -> None:
    """Close a finished sub-agent's fork; its borrowed client stays with the parent."""
    close = getattr(llm, "close", None)
    if getattr(llm, "_borrowed_client", False) and callable(close):
        try:
            await close()
        except Exception as exc:
            logger.debug("Sub-agent provider fork close failed", error=str(exc))


def resolve_subagent_llm(
    parent_llm: LLMProvider,
    config: SubAgentConfig,
    *,
    subagent_models: dict[str, str] | None = None,
) -> LLMProvider:
    """Resolve a profile selector or a same-provider model as the sub-agent's own provider."""
    configured = (config.model or "").strip()
    lowered = configured.lower()
    table_name = (subagent_models or {}).get(config.name, "").strip()
    if not table_name:
        table_name = get_subagent_models().get(config.name, "").strip()
    uses_table = bool(table_name) and (
        not configured
        or lowered in _NAMED_DEFAULT_SENTINELS | _INHERIT_PARENT_SENTINELS
    )
    name = table_name if uses_table else configured
    if name.startswith("@"):
        try:
            parse_variation_selector(name)
        except ValueError:
            return fork_llm(parent_llm)
    if not uses_table and (
        not name or lowered in _NAMED_DEFAULT_SENTINELS | _INHERIT_PARENT_SENTINELS
    ):
        return fork_llm(parent_llm)

    # Direct lookup avoids warning for valid raw model IDs that are not profiles.
    profile = get_profile(name)
    if profile is not None:
        return _create_from_profile(profile)
    if "/" in name and missing_provider(name):
        raise unresolved_model(name)

    if "@" in name:
        raise LLMNotConfiguredError(
            f"Sub-agent {config.name!r} requested model {name!r}, which did not "
            "resolve to a known LLM profile."
        )

    try:
        sibling = parent_llm.with_model(name)
        if sibling is not parent_llm:
            identity = model_identity_for(parent_llm).with_model(name)
            sibling._model_identity = identity
    except Exception as exc:
        logger.warning(
            "Sub-agent raw model override failed; inheriting parent LLM",
            subagent_name=config.name,
            model=name,
            error=str(exc),
        )
        sibling = parent_llm
    return fork_llm(sibling)
