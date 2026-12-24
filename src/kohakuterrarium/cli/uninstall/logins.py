"""Keys and logins that KT keeps in the keychain of the system."""

from kohakuterrarium import mcp
from kohakuterrarium.llm.profiles import secret_store
from kohakuterrarium.mcp.client import MCPServerConfig
from kohakuterrarium.studio.identity.mcp.servers import load_servers
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def forget_logins() -> None:
    """Delete the keys of the providers and the logins at MCP servers from it."""
    for provider in secret_store.stored_providers():
        secret_store.drop(provider)
    for server in load_servers():
        try:
            mcp.oauth.logout(MCPServerConfig.from_entry(server))
        except Exception as exc:  # without the SDK or a keychain, or never logged in
            logger.debug("No login was forgotten", error=str(exc))


__all__ = ["forget_logins"]
