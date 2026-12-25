"""Release and inspect the handles of a KohakuVault file: one table, or all of them.

A wrapper names the table it stands for ``raw``.
"""

from typing import Any

from kohakuterrarium.session.vault.lenient import is_file_damage
from kohakuterrarium.session.vault.library import KVault, Vault
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def let_go(handle: KVault | Vault | None) -> None:
    """Release a handle that cannot be closed; what waits in it is given up."""
    if handle is not None:
        handle.close(discard=True)


def dispose(handle: Any) -> bool:
    """Close a handle and say whether it holds nothing any more; raise if that failed.

    One of a damaged file, whose last rows cannot be written, is let go.
    """
    match handle:
        case object(raw=inner):
            return dispose(inner)
        case KVault() | Vault():
            try:
                handle.close()
            except Exception as error:
                if not is_file_damage(error):
                    raise
                logger.warning("Damaged file let go", error=str(error))
                let_go(handle)
        case _:
            handle.close()
    return is_disposed(handle)


def is_disposed(handle: Any) -> bool:
    """Whether ``handle`` no longer holds a native connection."""
    match handle:
        case object(raw=inner):
            return is_disposed(inner)
        case object(closed=bool(closed)):
            return closed
        case _:
            return bool(getattr(handle, "_closed", False))
