"""Expose the FastAPI server's authentication and authorization surface.

Authentication remains an API adapter concern rather than part of the core agent
framework. This module centralizes the router, configuration, user dependencies,
and public user model consumed by sibling API modules.
"""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "AuthConfig": "kohakuterrarium.api.auth.config",
    "load_auth_config": "kohakuterrarium.api.auth.config",
    "unread_settings": "kohakuterrarium.api.auth.config",
    "SESSION_COOKIE_NAME": "kohakuterrarium.api.auth.dependencies",
    "get_auth_config": "kohakuterrarium.api.auth.dependencies",
    "get_current_user": "kohakuterrarium.api.auth.dependencies",
    "get_optional_user": "kohakuterrarium.api.auth.dependencies",
    "verify_admin_token": "kohakuterrarium.api.auth.dependencies",
    "User": "kohakuterrarium.api.auth.accounts.models",
    "router": "kohakuterrarium.api.auth.routes",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
