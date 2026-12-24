"""Looks that a user makes: pictures that come in, are checked, and become a look.

- ``limits``, ``faults``: what may come in and what is said when it may not
- ``package``, ``clip``: reading a zip file and one picture that nobody has checked
- ``build``: what the page draws, always drawn anew by KT
- ``draft``, ``shelf``: a look in the making, and those that are kept
"""

from kohakuterrarium.looks.made.shelf import MADE, MadeLooks, looks_folder

__all__ = ["MADE", "MadeLooks", "looks_folder"]
