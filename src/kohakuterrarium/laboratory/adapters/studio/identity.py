"""Serve the identity records and logins of a node to the laboratory.

A worker answers the host, which manages the worker's own logins this way. The
host answers workers, which get the logins their creatures use and nothing else.
"""

from typing import Any

from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.adapters.studio.lending import (
    CODEX,
    LoginLending,
    LoginNotLentError,
)
from kohakuterrarium.laboratory.protocols import LabRegistrar
from kohakuterrarium.laboratory.profile_record import profile_record
from kohakuterrarium.llm.codex.auth import (
    CodexTokens,
    refresh_subscription_tokens,
)
from kohakuterrarium.llm.codex.claims import account_id_from_id_token
from kohakuterrarium.studio.identity.api_keys import (
    get_existing_key,
    list_keys_payload,
    remove_key,
    set_key,
)
from kohakuterrarium.studio.identity.codex.oauth import (
    consume_reset_credit_async as codex_consume_reset_credit,
    get_status as codex_get_status,
    get_usage_async as codex_get_usage,
    login_async as codex_login_async,
)
from kohakuterrarium.studio.identity.llm.profiles import list_profiles_payload
from kohakuterrarium.studio.identity.grok.subscription import (
    get_status as grok_get_status,
    get_usage as grok_get_usage,
)
from kohakuterrarium.studio.identity.mcp.servers import load_servers
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class StudioIdentityAdapter:
    """Serve the identity state of this node through ``studio.identity``."""

    NAMESPACE = "studio.identity"

    def __init__(self, lab_node: LabRegistrar) -> None:
        self._node = lab_node
        self._lending = LoginLending(lab_node)
        lab_node.register_app_extension(self.NAMESPACE, self._dispatch)
        logger.info("lab adapter registered", namespace=self.NAMESPACE)

    def detach(self) -> None:
        self._node.unregister_app_extension(self.NAMESPACE)
        logger.info("lab adapter detached", namespace=self.NAMESPACE)

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any]:
        try:
            return await self._handle(msg)
        except LoginNotLentError as e:
            return {"error": {"kind": "not_allowed", "message": str(e)}}
        except LLMNotConfiguredError as e:
            return {"error": {"kind": "not_found", "message": str(e)}}
        except KeyError as e:
            return {"error": {"kind": "not_found", "message": str(e)}}
        except (LookupError,) as e:
            return {"error": {"kind": "not_found", "message": str(e)}}
        except ValueError as e:
            return {"error": {"kind": "invalid", "message": str(e)}}
        except Exception as e:  # pragma: no cover - defensive
            logger.exception("studio.identity handler failed: %s", msg.type)
            return {"error": {"kind": "identity", "message": str(e)}}

    def _check_lent(
        self, msg: AppMessage, provider: Any, *, renewable: bool = False
    ) -> None:
        """Raise when a worker asks for a login its creatures do not use."""
        if msg.sender_node != HOST_NODE_ID and isinstance(provider, str):
            self._lending.check(msg.sender_node, provider, renewable=renewable)

    async def _handle(self, msg: AppMessage) -> dict[str, Any]:
        match msg.type:
            case "get_api_key":
                self._check_lent(msg, msg.body.get("provider"))
                return self._op_get_api_key(msg.body)
            case "get_profile":
                return self._op_get_profile(msg.body)
            case "list_profiles":
                return {"profiles": list_profiles_payload()}
            case "get_mcp_server":
                return self._op_get_mcp_server(msg.body)
            case "list_mcp_servers":
                return {"servers": load_servers()}
            case "get_codex_token":
                self._check_lent(msg, CODEX, renewable=True)
                return await self._op_get_codex_token()
            case "list_keys":
                return {"providers": list_keys_payload()}
            case "save_key":
                return self._op_save_key(msg.body)
            case "remove_key":
                return self._op_remove_key(msg.body)
            case "codex_login":
                return await self._op_codex_login()
            case "codex_status":
                return codex_get_status()
            case "grok_status":
                return grok_get_status()
            case "grok_usage":
                return await grok_get_usage()
            case "codex_usage":
                return await codex_get_usage()
            case "codex_reset_consume":
                return await self._op_codex_reset_consume(msg.body)
            case _:
                return {
                    "error": {
                        "kind": "unknown_type",
                        "message": f"unsupported studio.identity type: {msg.type!r}",
                    }
                }

    def _op_get_api_key(self, body: dict[str, Any]) -> dict[str, Any]:
        provider = body.get("provider")
        if not isinstance(provider, str) or not provider:
            raise ValueError("provider is required")
        key = get_existing_key(provider)
        if not key:
            raise KeyError(f"no API key configured for provider {provider!r}")
        return {"key": key}

    async def _op_get_codex_token(self) -> dict[str, Any]:
        """Return a valid Codex access token, without what could renew it."""
        tokens = CodexTokens.load()
        if tokens is None or not tokens.access_token:
            raise KeyError("no Codex tokens configured on the host")
        if tokens.is_expired():
            tokens = await refresh_subscription_tokens(tokens)
        return {
            "tokens": {
                "access_token": tokens.access_token,
                "expires_at": tokens.expires_at,
                "account_id": tokens.account_id
                or account_id_from_id_token(tokens.id_token),
            }
        }

    def _op_get_profile(self, body: dict[str, Any]) -> dict[str, Any]:
        name = body.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("name is required")
        provider = body.get("provider")
        profile = profile_record(f"{provider}/{name}" if provider else name)
        if profile is not None:
            return {"profile": profile}
        raise KeyError(f"no LLM profile named {name!r}")

    def _op_save_key(self, body: dict[str, Any]) -> dict[str, Any]:
        provider = body.get("provider")
        key = body.get("key")
        if not isinstance(provider, str) or not provider:
            raise ValueError("provider is required")
        if not isinstance(key, str) or not key:
            raise ValueError("key is required")
        set_key(provider, key)
        return {"status": "saved", "provider": provider}

    def _op_remove_key(self, body: dict[str, Any]) -> dict[str, Any]:
        provider = body.get("provider")
        if not isinstance(provider, str) or not provider:
            raise ValueError("provider is required")
        remove_key(provider)
        return {"status": "removed", "provider": provider}

    async def _op_codex_login(self) -> dict[str, Any]:
        """Authenticate Codex on this node because its tokens are process-bound."""
        result = await codex_login_async()
        return result

    async def _op_codex_reset_consume(self, body: dict[str, Any]) -> dict[str, Any]:
        """Redeem a reset credit using this node's process-bound Codex account."""
        return await codex_consume_reset_credit(
            idempotency_key=body.get("idempotency_key") or None,
            credit_id=body.get("credit_id") or None,
        )

    def _op_get_mcp_server(self, body: dict[str, Any]) -> dict[str, Any]:
        name = body.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("name is required")
        for server in load_servers():
            if server.get("name") == name:
                return {"server": server}
        raise KeyError(f"no MCP server named {name!r}")


__all__ = ["StudioIdentityAdapter"]
