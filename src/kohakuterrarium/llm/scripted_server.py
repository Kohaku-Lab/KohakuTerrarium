"""Whether a KT server that already runs answers with scripted models."""

import httpx

from kohakuterrarium.llm.scripted_model import scripted_models, stop


def require_scripted_server(url: str) -> None:
    """End the process when scripted models are required and the server at ``url`` has real ones.

    With no server there, the caller goes on.
    """
    if not scripted_models():
        return
    try:
        health = httpx.get(f"{url}/healthz", timeout=5, trust_env=False).json()
    except httpx.ConnectError:
        return
    except httpx.HTTPError as exc:
        stop(f"the KT server at {url} did not say which models it uses: {exc}")
    except ValueError:
        health = {}
    if not isinstance(health, dict) or health.get("model") != "scripted":
        stop(f"the KT server at {url} was started without it and uses real models.")


__all__ = ["require_scripted_server"]
