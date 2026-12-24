"""What a creature does on its screen now and did last, for the user who watches."""

from typing import Any

PAST = 3
TARGET_SHOWN = 60


class Steps:
    """The step that runs and the last few, each as ``{"kind", "target", …}``.

    A step names what it is for and never what is typed: only the ``length`` of that.
    """

    def __init__(self) -> None:
        self._now: dict[str, Any] | None = None
        self._past: list[dict[str, Any]] = []

    def begin(self, kind: str, target: str = "", **more: Any) -> None:
        self.end()
        said = {"kind": kind, "target": _cut(" ".join(target.split())), **more}
        self._now = {name: value for name, value in said.items() if value}

    def end(self) -> None:
        """The step that ran is over; the next one may follow."""
        if self._now is not None:
            self._past = [*self._past, self._now][-PAST:]
            self._now = None

    def state(self) -> dict[str, Any]:
        return {"step": self._now, "past": list(self._past)}


def _cut(text: str) -> str:
    return text if len(text) <= TARGET_SHOWN else text[: TARGET_SHOWN - 1] + "…"
