"""``kt-link`` as on a computer that has not the files of KT.

``python far_computer.py FOLDER CLIENT ARGS...`` runs the program CLIENT, for which no
file below FOLDER exists.
"""

import os
import runpy
import sys


def main() -> None:
    folder, client = os.path.normcase(sys.argv[1]), sys.argv[2]
    found = os.stat

    def stat(path, *args, **kwargs):
        if isinstance(path, str | os.PathLike):
            if os.path.normcase(os.fspath(path)).startswith(folder):
                raise FileNotFoundError(2, "No such file", os.fspath(path))
        return found(path, *args, **kwargs)

    # What Windows asks instead of ``os.stat``.
    os.stat = stat
    os.path.isfile = lambda path: _is_file(stat, path)
    sys.argv = sys.argv[2:]
    runpy.run_path(client, run_name="__main__")


def _is_file(stat, path) -> bool:
    try:
        return (stat(path).st_mode & 0o170000) == 0o100000
    except OSError:
        return False


if __name__ == "__main__":
    main()
