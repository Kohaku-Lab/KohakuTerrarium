"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.output`."""

from types import SimpleNamespace

from kohakuterrarium.builtins.ktui.output import KtuiOutput


class _View:
    def __init__(self):
        self.jobs = {"bash_6ebd80": object(), "read_fbce44": object(), "keep_1": 1}
        self.rendered = []

    def render(self, *args):
        self.rendered.append(args)


def test_background_results_clear_every_delivered_job_and_show_counts():
    view = _View()
    output = KtuiOutput(SimpleNamespace(), view)
    labels = ["bash[6ebd80]", "read[fbce44]", "read[0e88b3]"]
    output.on_activity_with_metadata(
        "background_result",
        "",
        {
            "job_id": "bash_6ebd80",
            "labels": labels,
            "jobs": [{"job_id": "bash_6ebd80"}, {"job_id": "read_fbce44"}],
        },
    )
    assert view.jobs == {"keep_1": 1}
    assert view.rendered == [
        (
            "notice",
            "↙ background 3 results delivered · read ×2 · bash ×1",
            "accent",
            None,
        )
    ]
    view.rendered.clear()
    output.on_activity_with_metadata(
        "background_result", "", {"job_id": "bash_1", "label": "bash[6ebd80]"}
    )
    assert view.rendered == [
        ("notice", "↙ background result delivered · bash", "accent", None)
    ]
