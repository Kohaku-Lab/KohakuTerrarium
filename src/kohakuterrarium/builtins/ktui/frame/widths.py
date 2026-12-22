"""The terminal's width decides what stands side by side; nothing else here does."""

# below: one thing at a time; from ``WIDE`` on: room for a third column
NARROW = 100
WIDE = 160


def is_narrow(columns: int) -> bool:
    return columns < NARROW


def list_columns(columns: int) -> int:
    """The list of a page beside its detail."""
    return 48 if columns >= WIDE else 40
