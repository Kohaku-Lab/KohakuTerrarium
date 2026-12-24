"""The access log leaves out what a page asks every second, and nothing else."""

import logging

import pytest

from kohakuterrarium.api.app import PollingAccessLogFilter

ACTIVE = "/api/sessions/active"


@pytest.mark.parametrize(
    "method, path, status, shown",
    [
        ("GET", ACTIVE, 200, False),
        ("GET", f"{ACTIVE}/graph_x", 200, False),
        ("GET", f"{ACTIVE}?x=1", 200, False),
        ("GET", ACTIVE, 500, True),
        ("GET", ACTIVE, 404, True),
        ("POST", ACTIVE, 200, True),
        ("GET", "/api/sessions/actively", 200, True),
        ("GET", "/api/sessions", 200, True),
    ],
)
def test_only_polls_that_went_well_are_left_out(method, path, status, shown):
    line = ("1.2.3.4:1", method, path, "1.1", status)
    record = logging.makeLogRecord({"msg": '%s - "%s %s HTTP/%s" %d', "args": line})
    assert PollingAccessLogFilter().filter(record) is shown


@pytest.mark.parametrize("args", [None, ("short",)])
def test_a_line_of_another_shape_is_shown(args):
    record = logging.makeLogRecord({"msg": "words", "args": args})
    assert PollingAccessLogFilter().filter(record)
