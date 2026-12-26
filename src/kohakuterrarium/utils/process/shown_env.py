"""The environment of this process as people may see it."""

import os

_SECRET = ("API_KEY", "TOKEN", "SECRET", "PASSWORD", "AUTH")


def shown_env() -> dict[str, str]:
    """The variables whose names do not say that they hold a secret."""
    return {
        name: value
        for name, value in os.environ.items()
        if not any(sign in name.upper() for sign in _SECRET)
    }


__all__ = ["shown_env"]
