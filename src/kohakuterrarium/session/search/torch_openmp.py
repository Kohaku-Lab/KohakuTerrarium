"""Load the OpenMP library that torch ships before torch itself is imported."""

import ctypes
import importlib.util
import sys
from pathlib import Path

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def load_torch_openmp() -> bool:
    """Load torch's own ``libiomp5md.dll`` on Windows; tell whether it was loaded.

    A conda or mamba Python has an older library of the same name on the DLL
    path, with which torch cannot be imported. Whichever is loaded first is used.
    """
    if sys.platform != "win32" or "torch" in sys.modules:
        return False
    try:
        spec = importlib.util.find_spec("torch")
        if spec is None or not spec.origin:
            return False
        library = Path(spec.origin).parent / "lib" / "libiomp5md.dll"
        if not library.is_file():
            return False
        ctypes.WinDLL(str(library))
    except (ImportError, OSError, ValueError) as error:
        logger.debug("OpenMP library of torch not loaded", error=str(error))
        return False
    return True
