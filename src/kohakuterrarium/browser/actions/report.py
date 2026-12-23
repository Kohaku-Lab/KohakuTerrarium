"""What became of a batch, and the lines that tell it."""

from collections.abc import Callable
from dataclasses import dataclass

from kohakuterrarium.browser.actions.kinds import Action

DONE, FAILED, PENDING, SKIPPED = "done", "failed", "dialog pending", "not executed"


@dataclass(frozen=True)
class Outcome:
    """What happened to one action: done, failed, dialog pending or not executed.

    ``reason`` is fixed wording safe outside the untrusted wrapper;
    ``detail`` is page-derived text that goes inside it.
    """

    action: Action
    status: str
    reason: str = ""
    detail: str = ""


@dataclass(frozen=True)
class BatchReport:
    """Every action's outcome; ``lost`` when the browser went away mid-batch."""

    outcomes: list[Outcome]
    lost: bool = False

    @property
    def ok(self) -> bool:
        return all(o.status == DONE for o in self.outcomes)

    @property
    def stopped(self) -> Outcome | None:
        """The action the batch stopped at, if it stopped early."""
        return next((o for o in self.outcomes if o.status in (FAILED, PENDING)), None)


def format_report(report: BatchReport) -> str:
    """The per-action status lines of a batch."""
    done = sum(1 for o in report.outcomes if o.status == DONE)
    total = len(report.outcomes)
    stop = report.stopped
    head = f"Actions: {done} of {total} done"
    if stop is not None:
        head += f"; stopped at {stop.action.index + 1} ({stop.status})"
    lines = [head]
    for outcome in report.outcomes:
        line = f"{outcome.action.index + 1}. {outcome.action.label}: {outcome.status}"
        if outcome.reason:
            line += f" — {outcome.reason}"
        lines.append(line)
    return "\n".join(lines)


def format_details(
    report: BatchReport, shown: Callable[[str], str] = lambda detail: detail
) -> str:
    """``Action N: <detail>`` lines of page-derived detail, for inside the wrapper.

    ``shown`` turns each detail into the text that is shown.
    """
    return "\n".join(
        f"Action {o.action.index + 1}: {shown(o.detail)}"
        for o in report.outcomes
        if o.detail
    )
