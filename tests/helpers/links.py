"""Links between folders, which every account of every system may make."""

import subprocess
import sys


def link_folder(link, target):
    """Make ``link`` lead to the folder ``target``: a junction on Windows."""
    if sys.platform == "win32":
        command = ["cmd", "/c", "mklink", "/J", str(link), str(target)]
        subprocess.run(command, check=True, capture_output=True)
    else:
        link.symlink_to(target, target_is_directory=True)
