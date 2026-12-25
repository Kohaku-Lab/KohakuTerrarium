"""The program ``kt-link``, with which an agent outside KT takes part in a session.

It needs only Python's own library, because ``link/one_file.py`` makes one file of it for
a machine that has no KT.
"""

from kohakuterrarium.link.client.command_line import main

__all__ = ["main"]
