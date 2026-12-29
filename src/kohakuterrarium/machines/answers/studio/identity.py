"""Serve the identity records and logins of a node to the laboratory.

A worker answers the host, which manages the worker's own logins this way. The
host answers workers, which get the logins their creatures use and nothing else.
"""

import asyncio
import time
from dataclasses import asdict
from typing import Any

from kohakuterrarium.errors import ConflictError, LLMNotConfiguredError, error_text
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.machines.answers.studio.lending import (
    CODEX,
    LoginLending,
    LoginNotLentError,
)
from kohakuterrarium.laboratory.protocols import LabRegistrar
from kohakuterrarium.machines.profile_record import profile_record
from kohakuterrarium.llm.codex.auth import (
    CodexTokens,
    refresh_subscription_tokens,
)
from kohakuterrarium.llm.pictures.choice import told_to_worker
from kohakuterrarium.llm.profiles.compaction.idle import get_compact_when_idle
from kohakuterrarium.llm.profiles.compaction.model import get_compact_model
from kohakuterrarium.llm.profiles.resolve import get_default_model, unresolved_model
from kohakuterrarium.studio.identity.api_keys import (
    add_key,
    change_keys,
    keys_place,
    get_existing_key,
    key_of_id,
    list_keys_payload,
    remove_key,
    several_to_lend,
    set_key,
)
from kohakuterrarium.studio.identity.llm.profiles import list_profiles_payload
from kohakuterrarium.studio.identity.grok.subscription import (
    get_status as grok_get_status,
    get_usage as grok_get_usage,
)
from kohakuterrarium.studio.identity.mcp.record import MCPServerRequest
from kohakuterrarium.studio.identity.mcp.servers import (
    delete_server,
    load_servers,
    upsert_server,
)
from kohakuterrarium.studio.identity.session_summary import load_settings
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

codex_consume_reset_credit = deferred(
    "kohakuterrarium.studio.identity.codex.oauth:consume_reset_credit_async"
)
codex_get_status = deferred("kohakuterrarium.studio.identity.codex.oauth:get_status")
codex_get_usage = deferred(
    "kohakuterrarium.studio.identity.codex.oauth:get_usage_async"
)
codex_login_async = deferred("kohakuterrarium.studio.identity.codex.oauth:login_async")

listed_mcp_servers = deferred("kohakuterrarium.studio.identity.mcp.managed:listed")
change_mcp_server = deferred("kohakuterrarium.studio.identity.mcp.managed:change")
try_mcp_server = deferred("kohakuterrarium.studio.identity.mcp.managed:try_server")

key_state_of = deferred("kohakuterrarium.llm.keys.states:KeyState.of_dict")
note_refused = deferred("kohakuterrarium.llm.keys.states:note_refused")
note_works = deferred("kohakuterrarium.llm.keys.states:note_works")

# What the request ``add_key`` has.
_ADDED = ("provider", "key", "name")

logger = get_logger(__name__)


class StudioIdentityAdapter:
    """Serve the identity state of this node through ``studio.identity``."""

    NAMESPACE = "studio.identity"

    def __init__(self, lab_node: LabRegistrar) -> None:
        self._node = lab_node
        self._lending = LoginLending(lab_node)
        self._codex_login: asyncio.Task[dict[str, Any]] | None = None
        lab_node.register_app_extension(self.NAMESPACE, self._dispatch)
        logger.info("lab adapter registered", namespace=self.NAMESPACE)

    def detach(self) -> None:
        self._end_codex_login()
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
            return {"error": {"kind": "not_found", "message": error_text(e)}}
        except (LookupError,) as e:
            return {"error": {"kind": "not_found", "message": error_text(e)}}
        except ConflictError as e:
            return {"error": {"kind": "changed", "message": str(e)}}
        except ValueError as e:
            return {"error": {"kind": "invalid", "message": str(e)}}
        except Exception as e:  # pragma: no cover - defensive
            logger.exception("studio.identity handler failed: %s", msg.type)
            return {"error": {"kind": "identity", "message": error_text(e)}}

    def _check_lent(self, msg: AppMessage, provider: Any) -> None:
        """Raise when a worker asks for a login its creatures do not use."""
        if msg.sender_node != HOST_NODE_ID and isinstance(provider, str):
            self._lending.check(msg.sender_node, provider)

    async def _handle(self, msg: AppMessage) -> dict[str, Any]:
        match msg.type:
            case "get_api_key":
                self._check_lent(msg, msg.body.get("provider"))
                return self._op_get_api_key(msg.body)
            case "get_profile":
                return self._op_get_profile(msg.body)
            case "get_compact_model":
                if msg.sender_node != HOST_NODE_ID:
                    self._lending.note_work(msg.sender_node)
                return {
                    "model": get_compact_model(),
                    "when_idle": get_compact_when_idle(),
                }
            case "get_session_summary":
                if msg.sender_node != HOST_NODE_ID:
                    self._lending.note_work(msg.sender_node)
                return asdict(await asyncio.to_thread(load_settings))
            case "get_pictures":
                if msg.sender_node != HOST_NODE_ID:
                    self._lending.note_work(msg.sender_node)
                return await asyncio.to_thread(
                    told_to_worker,
                    str(msg.body.get("selector") or ""),
                    str(msg.body.get("own_provider") or ""),
                )
            case "get_default_model":
                if msg.sender_node != HOST_NODE_ID:
                    self._lending.note_work(msg.sender_node)
                return {"model": await asyncio.to_thread(get_default_model)}
            case "list_profiles":
                return {"profiles": list_profiles_payload()}
            case "get_mcp_server":
                return self._op_get_mcp_server(msg.body)
            case "list_mcp_servers":
                return {"servers": listed_mcp_servers()}
            case "save_mcp_server":
                server = MCPServerRequest(**msg.body["server"]).model_dump()
                upsert_server(server)
                return {"status": "saved", "name": server["name"]}
            case "change_mcp_server":
                given = {key: msg.body[key] for key in ("name", "changes", "based_on")}
                saved = change_mcp_server(**given)
                return {"status": "saved", "name": saved["name"], "server": saved}
            case "remove_mcp_server":
                return self._op_remove_mcp_server(msg.body)
            case "test_mcp_server":
                return await try_mcp_server(msg.body["name"], msg.body.get("changes"))
            case "get_codex_token":
                self._check_lent(msg, CODEX)
                return await self._op_get_codex_token()
            case "list_keys":
                return {"providers": list_keys_payload(), "stored_in": keys_place()}
            case "save_key":
                return self._op_save_key(msg.body)
            case "add_key":
                key_id = add_key(*(str(msg.body[one]) for one in _ADDED))
                return {
                    "status": "saved",
                    "provider": msg.body["provider"],
                    "id": key_id,
                }
            case "change_keys":
                change_keys(str(msg.body["provider"]), **msg.body["change"])
                return {"status": "saved", "provider": msg.body["provider"]}
            case "note_key":
                self._check_lent(msg, msg.body.get("provider"))
                return self._op_note_key(msg.body)
            case "remove_key":
                return self._op_remove_key(msg.body)
            case "codex_login":
                return await self._op_codex_login()
            case "codex_login_code":
                return await self._op_codex_login_code()
            case "codex_login_wait":
                return await self._op_codex_login_wait()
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
        return {"key": key, **several_to_lend(provider)}

    def _op_note_key(self, body: dict[str, Any]) -> dict[str, Any]:
        """Take over what a worker found out about a key it was lent."""
        key = key_of_id(str(body["provider"]), str(body.get("id") or ""))
        if (state := key_state_of(body.get("state"))) is None:
            note_works(body["provider"], key)
        else:
            until = state.until if state.told else None
            note_refused(body["provider"], key, state.kind, until)
        return {"status": "noted"}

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
                "expires_in": tokens.expires_at - time.time(),
                "account_id": tokens.account,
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
        raise KeyError(str(unresolved_model(name, provider or "")))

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
        remove_key(provider, str(body.get("id") or ""))
        return {"status": "removed", "provider": provider}

    async def _op_codex_login(self) -> dict[str, Any]:
        """Authenticate Codex on this node because its tokens are process-bound."""
        result = await codex_login_async()
        return result

    async def _op_codex_login_code(self) -> dict[str, Any]:
        """Begin a sign-in by code in place of an earlier one; answers with the code."""
        self._end_codex_login()
        shown: asyncio.Future[dict[str, Any]] = (
            asyncio.get_running_loop().create_future()
        )

        def show(url: str, code: str, seconds: int) -> None:
            shown.set_result({"url": url, "code": code, "seconds": seconds})

        login = asyncio.create_task(codex_login_async(way="code", on_device_code=show))
        self._codex_login = login
        await asyncio.wait({login, shown}, return_when=asyncio.FIRST_COMPLETED)
        return shown.result() if shown.done() else self._codex_login_end(login)

    async def _op_codex_login_wait(self) -> dict[str, Any]:
        """Answer once the sign-in that ``codex_login_code`` began has ended."""
        login = self._codex_login
        if login is None:
            raise ValueError("no Codex sign-in has begun on this machine")
        await asyncio.wait({login})
        return self._codex_login_end(login)

    @staticmethod
    def _codex_login_end(login: asyncio.Task[dict[str, Any]]) -> dict[str, Any]:
        if login.cancelled():
            raise ValueError("another Codex sign-in took the place of this one")
        return login.result()

    def _end_codex_login(self) -> None:
        if self._codex_login is not None:
            self._codex_login.cancel()

    async def _op_codex_reset_consume(self, body: dict[str, Any]) -> dict[str, Any]:
        """Redeem a reset credit using this node's process-bound Codex account."""
        return await codex_consume_reset_credit(
            idempotency_key=body.get("idempotency_key") or None,
            credit_id=body.get("credit_id") or None,
        )

    def _op_remove_mcp_server(self, body: dict[str, Any]) -> dict[str, Any]:
        name = str(body.get("name") or "")
        if not delete_server(name):
            raise LookupError(f"MCP server not found: {name}")
        return {"status": "removed", "name": name}

    def _op_get_mcp_server(self, body: dict[str, Any]) -> dict[str, Any]:
        name = body.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("name is required")
        for server in load_servers():
            if server.get("name") == name:
                return {"server": server}
        raise KeyError(f"no MCP server named {name!r}")


__all__ = ["StudioIdentityAdapter"]
