"""Release and inspect native KohakuVault table handles.

A wrapper names the table it stands for ``raw``.
"""

import gc
from typing import Any

from kohakuterrarium.session.vault.lenient import is_file_damage
from kohakuterrarium.session.vault.library import KVault, TextVault, VectorKVault
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _close(handle: KVault) -> None:
    """Close a table; one of a damaged file, whose last flush fails, is let go."""
    try:
        handle.close()
        return
    except Exception as error:
        if not is_file_damage(error):
            raise
        logger.warning("Table of a damaged file let go", error=str(error))
    let_go(handle)


def let_go(handle: Any) -> None:
    """Release the connections of a table that cannot be closed; nothing is flushed."""
    match handle:
        case TextVault():
            dispose(handle)
        case KVault():
            handle._closed = True
            handle._inner = None
            handle._stop_daemon_thread()
        case _:
            return
    # The frames of errors met before hold the connection until they are collected.
    gc.collect()


def dispose(handle: Any) -> bool:
    """Release one table's native connections; raise if release failed.

    Returns False when the handle closed but a background flush worker is
    still alive, so the caller cannot prove the file was released.
    """
    match handle:
        case object(raw=inner):
            return dispose(inner)
        case TextVault():
            # TextVault has no close(); its native object owns the connection.
            try:
                del handle._vault
            except AttributeError:
                pass
            return True
        case KVault():
            daemon = getattr(handle, "_daemon_thread", None)
            _close(handle)
            return not (daemon is not None and daemon.is_alive())
        case VectorKVault():
            handle.close()
            return True
        case _:
            handle.close()
            return True


def is_disposed(handle: Any) -> bool:
    """Whether ``handle`` no longer holds a native connection."""
    match handle:
        case object(raw=inner):
            return is_disposed(inner)
        case TextVault():
            return not hasattr(handle, "_vault")
        case KVault():
            return bool(handle._closed)
        case VectorKVault():
            return handle._native is None
        case _:
            return bool(getattr(handle, "_closed", False))
