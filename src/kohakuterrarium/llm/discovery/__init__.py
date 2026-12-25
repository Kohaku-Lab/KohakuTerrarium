"""Which models a provider offers."""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    name: "kohakuterrarium.llm.discovery.discovery"
    for name in (
        "DiscoveredModel",
        "ModelDiscoveryError",
        "discover_models",
        "suggested_presets",
        "supports_discovery",
    )
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
