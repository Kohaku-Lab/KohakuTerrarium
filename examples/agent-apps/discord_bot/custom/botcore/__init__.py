"""Implementation package for the Discord bot's custom modules.

Config files reference the thin entry modules one level up
(``custom/*.py``); everything they expose lives here.
"""

try:
    import discord  # noqa: F401
except ImportError as exc:
    raise ImportError("this example needs discord.py: pip install discord.py") from exc
