"""The files by which a worker that waits for its host and who brings the line meet, in the
folder of the worker."""

# Where the worker waits, on which computer, and that it is alive: a claim of
# ``utils/process/claim.py`` with ``socket`` and the version of its ``laboratory``.
NOTE = "meeting.json"
# Somebody wants the worker on another computer to end.
END = "meeting-end"

__all__ = ["END", "NOTE"]
