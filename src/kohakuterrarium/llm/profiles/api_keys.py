"""
Store provider API keys and resolve them from worker or standalone sources.
"""

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

import yaml

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.endpoint import is_near
from kohakuterrarium.llm.profiles import secret_store
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.env_interp import interpolate_env_vars
from kohakuterrarium.utils.file.computer import why_unreadable
from kohakuterrarium.utils.file.parsed import ParsedFile
from kohakuterrarium.utils.file.private import restrict_to_owner, write_private_text
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Preserve display constants while live I/O resolves the current config root.


_keys_file = ParsedFile(yaml.safe_load)


def _keys_path() -> Path:
    """Resolve the API key store against the current configuration root."""
    return config_path() / "api_keys.yaml"


def keys_stamp() -> tuple:
    """A value that differs after a key stored on this computer was changed."""
    return tuple(_file_stamp(p) for p in (_keys_path(), *secret_store.record_paths()))


def _file_stamp(path: Path) -> tuple[int, int] | None:
    try:
        found = path.stat()
    except OSError:
        return None
    return found.st_mtime_ns, found.st_size


# Sent and stored for a server that asks for no key, because every client sends one.
NO_KEY = "not-needed"

# Standalone fallback environment variables for built-in providers.
PROVIDER_KEY_MAP: dict[str, str] = {
    "openrouter": "OPENROUTER_API_KEY",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "mimo": "MIMO_API_KEY",
    "kimi-code": "KIMI_CODE_API_KEY",
    "glm-coding": "GLM_CODING_API_KEY",
}

# Workers install one synchronous resolver for local and host identity caches.
_resolver: Callable[[str], str] | None = None

_trial: ContextVar[tuple[str, str]] = ContextVar("api_key_trial", default=("", ""))


@contextmanager
def trial_key(provider: str, key: str) -> Iterator[None]:
    """Use ``key`` for ``provider`` inside the block without storing it."""
    token = _trial.set((provider, key))
    try:
        yield
    finally:
        _trial.reset(token)


def _tried(provider: str) -> str:
    name, key = _trial.get()
    return key if name and name == provider else ""


def register_api_key_resolver(resolver: Callable[[str], str]) -> None:
    """Install the authoritative synchronous credential resolver used by workers."""
    global _resolver
    _resolver = resolver


def clear_api_key_resolver() -> None:
    """Remove the installed credential resolver if present."""
    global _resolver
    _resolver = None


def save_api_key(provider: str, key: str) -> None:
    """Save an API key for a provider; an empty key removes it.

    With the keychain active the key goes there and never into the key file.
    """
    if secret_store.active():
        if key:
            secret_store.put(provider, key)
        else:
            secret_store.drop(provider)
        file_keys = _file_keys_to_change()
        if provider in file_keys:
            del file_keys[provider]
            _write_file_keys(file_keys)
        logger.info(
            "API key saved", provider=provider, store=secret_store.MODE_KEYCHAIN
        )
        return
    keys = _file_keys_to_change()
    if key:
        keys[provider] = key
    else:
        keys.pop(provider, None)
    _write_file_keys(keys)
    logger.info("API key saved", provider=provider)


def switch_secret_store(mode: str) -> int:
    """Move every stored key to ``mode`` (``file`` or ``keychain``); returns how many moved.

    Keys are written and read back at the destination before the source is
    emptied, so a failure part-way leaves every key where it was readable.
    """
    if mode == secret_store.MODE_KEYCHAIN:
        if not secret_store.keychain_available():
            raise secret_store.SecretStoreError("no system keychain is available")
        file_keys = _file_keys_to_change()
        moving = {name: key for name, key in file_keys.items() if key}
        for name, key in moving.items():
            secret_store.put(name, key)
            if secret_store.get(name) != key:
                raise secret_store.SecretStoreError(
                    f"the {name} key did not store correctly"
                )
        secret_store.set_configured_mode(mode)
        _write_file_keys({name: key for name, key in file_keys.items() if not key})
        return len(moving)
    if mode != secret_store.MODE_FILE:
        raise secret_store.SecretStoreError(f"unknown secret store {mode!r}")
    stored = secret_store.all_keys() if secret_store.keychain_available() else {}
    _write_file_keys({**_file_keys_to_change(), **stored})
    secret_store.set_configured_mode(mode)
    for name in stored:
        secret_store.drop(name)
    return len(stored)


def get_api_key(provider_or_env: str) -> str:
    """Resolve a provider key from the worker resolver or standalone file and env."""

    provider = provider_or_env
    for prov, env in PROVIDER_KEY_MAP.items():
        if provider_or_env == env:
            provider = prov
            break

    if tried := _tried(provider):
        return tried

    # Worker mode delegates the complete local/host resolution policy to the resolver.
    if _resolver is not None:
        try:
            key = _resolver(provider)
        except Exception:  # pragma: no cover - resolver failures are external
            logger.exception("api-key resolver raised; treating as miss")
            key = ""
        if key:
            return key
        # Resolver misses are terminal so credentials never leak from another source.
        logger.debug("no key on this worker, none lent by the host", provider=provider)
        return ""

    # Standalone resolution prefers the persisted key over environment fallbacks.
    keys = _load_api_keys()
    if provider in keys and keys[provider]:
        return keys[provider]
    env_var = PROVIDER_KEY_MAP.get(provider, provider_or_env)
    key = os.environ.get(env_var, "")
    if key:
        return key
    if provider_or_env != env_var:
        key = os.environ.get(provider_or_env, "")
    return key


def has_api_key(provider_or_env: str) -> bool:
    """Check credential availability without logging resolver misses."""
    provider = provider_or_env
    for prov, env in PROVIDER_KEY_MAP.items():
        if provider_or_env == env:
            provider = prov
            break
    if _resolver is not None:
        try:
            return bool(_resolver(provider))
        except Exception:  # pragma: no cover - resolver failures are external
            return False
    keys = _load_api_keys()
    if keys.get(provider):
        return True
    env_var = PROVIDER_KEY_MAP.get(provider, provider_or_env)
    return bool(os.environ.get(env_var, ""))


def local_backend_key(name: str, env_var: str) -> str:
    """Resolve a key stored under the provider or its env-var name, then that setting."""
    keys = _load_api_keys()
    stored = keys.get(name) or (keys.get(env_var) if env_var else "")
    return interpolate_env_vars(stored or os.environ.get(env_var, ""))


def stored_key(name: str) -> str:
    """The key saved under ``name``, not one from the environment."""
    return str(_load_api_keys().get(name) or "")


def backend_api_key(name: str, env_var: str) -> str:
    """Use the same scoped credential for discovery, chat and credential rotation."""
    if tried := _tried(name):
        return tried
    if _resolver is not None:
        return get_api_key(name) or (get_api_key(env_var) if env_var else "")
    return local_backend_key(name, env_var)


def usable_key(name: str, env_var: str, base_url: str) -> str:
    """The key to use a provider with, empty when it needs one that is not there.

    A server on this computer or in its network needs none, unless the provider
    names the variable that holds it.
    """
    key = backend_api_key(name, env_var)
    if key or env_var or not is_near(interpolate_env_vars(base_url or "")):
        return key
    return NO_KEY


def stored_keys() -> dict[str, str]:
    """Every key saved on this computer by its name, not those from the environment."""
    return _load_api_keys()


def list_api_keys() -> dict[str, str]:
    """List stored API keys (masked)."""
    keys = _load_api_keys()
    masked = {}
    for provider, key in keys.items():
        if key and len(key) > 8:
            masked[provider] = f"{key[:4]}...{key[-4:]}"
        elif key:
            masked[provider] = "****"
    return masked


def _load_api_keys() -> dict[str, str]:
    """Every stored key: the key file's, plus the keychain's when it is active."""
    keys = _load_file_keys()
    if secret_store.active():
        keys.update(secret_store.all_keys())
    return keys


def _write_file_keys(keys: dict[str, str]) -> None:
    path = _keys_path()
    write_private_text(path, yaml.dump(keys, default_flow_style=False))


def check_keys_readable() -> None:
    """Raise ``ConfigError`` when there is a key file that cannot be read."""
    _file_keys_to_change()


def _load_file_keys() -> dict[str, str]:
    """Load API keys from file; none when it cannot be read."""
    try:
        return _file_keys_to_change()
    except ConfigError as e:
        logger.warning("Failed to load API keys file", error=str(e), exc_info=True)
        return {}


def _file_keys_to_change() -> dict[str, str]:
    """The keys in the file, for who writes them back.

    Raises ``ConfigError`` when it cannot be read, so that it is not written over.
    """
    path = _keys_path()
    try:
        restrict_to_owner(path)
        data = _keys_file.read(path)
    except FileNotFoundError:
        return {}
    except (OSError, yaml.YAMLError, ValueError) as exc:
        raise ConfigError(why_unreadable(path, exc)) from exc
    if data is not None and not isinstance(data, dict):
        raise ConfigError(f"Cannot read {path.name}: it is not a list of keys by name.")
    return data or {}
