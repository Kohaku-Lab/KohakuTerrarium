"""Serialize a selected preset and its effective transport for a laboratory worker."""

from kohakuterrarium.llm.dialect import validate_api_dialect
from kohakuterrarium.llm.profiles.backend_registry import package_backends
from kohakuterrarium.llm.profiles.backends import effective_native_tools, load_backends
from kohakuterrarium.llm.profiles.outage import saved_outage
from kohakuterrarium.llm.profiles.resolve import _get_preset_definition
from kohakuterrarium.llm.profiles.types import LLMPreset


def profile_record(
    selector: str, *, definitions: dict[tuple[str, str], LLMPreset] | None = None
) -> dict | None:
    preset = _get_preset_definition(selector, definitions=definitions)
    if preset is None:
        return None
    backend = load_backends().get(preset.provider)
    if backend is None:
        return None
    provided = package_backends().get(backend.backend_type)
    validate_api_dialect(preset.api_dialect, backend.backend_type or "openai")
    return {
        **preset.to_dict(),
        **(
            {"backend_api_dialect": backend.api_dialect}
            if backend.api_dialect is not None
            else {}
        ),
        **({"backend_package": provided.package} if provided else {}),
        "name": preset.name,
        "backend_type": backend.backend_type,
        "base_url": backend.base_url,
        "api_key_env": backend.api_key_env,
        "backend_provider_name": backend.provider_name,
        "backend_native_tools": effective_native_tools(backend),
        "backend_outage": saved_outage(preset.provider),
    }
