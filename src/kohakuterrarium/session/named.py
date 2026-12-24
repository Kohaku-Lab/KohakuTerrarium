"""Who gave a session its name, as its metadata says it."""

from collections.abc import Mapping
from typing import Any

# The name and who gave it, "user" or "kt"; says nothing of any other name.
NAME_BY_KEY = "name_by"


def named_by_user(meta: Mapping[str, Any]) -> bool:
    """Whether the metadata records that a person gave the session the name it has."""
    name, by = meta.get(NAME_BY_KEY) or ("", "")
    return bool(name) and name == meta.get("name") and by == "user"


__all__ = ["NAME_BY_KEY", "named_by_user"]
