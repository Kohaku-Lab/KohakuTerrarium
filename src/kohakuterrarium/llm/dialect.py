"""Request dialect selection for OpenAI-compatible providers."""

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.discovery.endpoints import CATALOG_ENDPOINTS
from kohakuterrarium.utils.env_interp import interpolate_env_vars
from kohakuterrarium.llm.anthropic.cache import is_anthropic_endpoint

API_DIALECTS = ("generic", "gemini", "anthropic", "opencode-go")


def validate_api_dialect(value: str | None, backend_type: str = "openai") -> str | None:
    """Validate a configured override; None leaves the dialect unconfigured."""
    if value is None:
        return None
    if value not in API_DIALECTS:
        raise ConfigError(
            f"Invalid api_dialect {value!r}; expected one of {API_DIALECTS}"
        )
    if backend_type != "openai":
        raise ConfigError(
            f"api_dialect requires backend_type 'openai', not {backend_type!r}"
        )
    return value


def resolve_api_dialect(api_dialect: str | None, base_url: str | None) -> str:
    """Return the explicit dialect or the legacy endpoint-based default."""
    if api_dialect is not None:
        validate_api_dialect(api_dialect)
        return api_dialect
    url = base_url or ""
    if url.rstrip("/") == CATALOG_ENDPOINTS["opencode-go"]:
        return "opencode-go"
    if "generativelanguage.googleapis.com" in url:
        return "gemini"
    if is_anthropic_endpoint(url, None):
        return "anthropic"
    return "generic"


def configured_api_dialect(
    backend_type: str, selected_api_dialect: str | None, base_url: str | None
) -> str | None:
    """Preview the effective dialect for a configured backend on the current host."""
    if backend_type != "openai":
        return None
    return resolve_api_dialect(
        selected_api_dialect, interpolate_env_vars(base_url or "").strip()
    )
