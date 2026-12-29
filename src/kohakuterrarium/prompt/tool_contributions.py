"""Assemble deterministic prompt guidance from registered tool contributions.

Contributions use ``first``, ``normal``, and ``last`` buckets, then sort by tool
name within each bucket to keep prompt prefixes cache-stable.
"""

from collections.abc import Container, Iterable

from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.prompt.sections import Section, compose
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Invalid buckets degrade to normal without breaking prompt aggregation.
_BUCKETS = ("first", "normal", "last")


def _resolve_bucket(tool: BaseTool) -> str:
    """Return a valid contribution bucket, warning on invalid values."""
    raw = getattr(tool, "prompt_contribution_bucket", "normal") or "normal"
    if raw not in _BUCKETS:
        logger.warning(
            "Unknown prompt_contribution_bucket, falling back to 'normal'",
            tool_name=getattr(tool, "tool_name", "?"),
            bucket=raw,
        )
        return "normal"
    return raw


def _guidance_of(tool: BaseTool) -> str | None:
    """What the config of the creature says of the tool, else what the tool says."""
    own = tool.config.extra.get("guidance")
    return tool.prompt_contribution() if own is None else str(own)


def collect_tool_contributions(
    registry: Registry | None,
    names: Iterable[str] | None = None,
    renderers: Container[str] | None = None,
) -> list[tuple[str, str, str]]:
    """Collect non-empty contributions from registered :class:`BaseTool` instances.

    ``names`` limits collection to the model-visible tools; ``None`` takes all.
    ``renderers`` are those the attached outputs draw; ``None`` leaves nothing out.
    """
    if registry is None:
        return []

    triples: list[tuple[str, str, str]] = []
    for name in registry.list_tools() if names is None else names:
        tool = registry.get_tool(name) if hasattr(registry, "get_tool") else None
        if tool is None or not isinstance(tool, BaseTool):
            continue
        if renderers is not None and any(
            renderer not in renderers for renderer in tool.guidance_renderers
        ):
            continue

        try:
            contribution = _guidance_of(tool)
        except Exception as exc:  # pragma: no cover - isolate tool extensions
            logger.warning(
                "prompt_contribution raised — skipping",
                tool_name=name,
                error=str(exc),
            )
            continue

        if not contribution:
            continue

        bucket = _resolve_bucket(tool)
        triples.append((bucket, name, contribution.strip()))

    return triples


def tool_guidance_sections(
    registry: Registry | None,
    names: Iterable[str] | None = None,
    renderers: Container[str] | None = None,
) -> list[Section]:
    """One part for each tool that contributes guidance, in a cache-stable order."""
    triples = collect_tool_contributions(registry, names, renderers)
    by_bucket: dict[str, list[tuple[str, str]]] = {b: [] for b in _BUCKETS}
    for bucket, name, contribution in triples:
        by_bucket[bucket].append((name, contribution))
    for entries in by_bucket.values():
        entries.sort(key=lambda pair: pair[0])

    return [
        Section(
            f"guidance:{name}",
            f"- **{name}**: {contribution}",
            group="## Tool guidance\n\n",
            joint="\n",
        )
        for bucket in _BUCKETS
        for name, contribution in by_bucket[bucket]
    ]


def build_tool_guidance_section(
    registry: Registry | None,
    names: Iterable[str] | None = None,
    renderers: Container[str] | None = None,
) -> str:
    """The ``## Tool guidance`` part of a prompt; empty without a contribution."""
    return compose(tool_guidance_sections(registry, names, renderers))
