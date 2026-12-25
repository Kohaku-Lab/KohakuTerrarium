"""numpy with few threads of its own.

Its library for matrices reserves 30 MB for each core of the computer in every process
that imports it, and KT only compares one vector with a table.
"""

import importlib
import os
import sys

VARIABLE = "OPENBLAS_NUM_THREADS"
THREADS = 4


def import_numpy() -> None:
    """Import numpy with at most :data:`THREADS` threads, unless ``VARIABLE`` is set.

    The environment stays as it was, so programs that creatures start use every core.
    """
    if "numpy" in sys.modules or VARIABLE in os.environ:
        return
    os.environ[VARIABLE] = str(min(THREADS, os.cpu_count() or 1))
    try:
        importlib.import_module("numpy")
    except ImportError:
        # kohakuvault says so better.
        pass
    finally:
        del os.environ[VARIABLE]


__all__ = ["THREADS", "VARIABLE", "import_numpy"]
