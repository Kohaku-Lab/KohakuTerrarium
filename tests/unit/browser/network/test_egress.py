"""Where a navigation went, as the proxy records it, and why a hop was refused."""

import pytest

from kohakuterrarium.browser.network.egress import (
    blocked_hops,
    blocked_reason,
    endpoint_of,
    hop_note,
    unreachable,
)
from kohakuterrarium.browser.network.policy import NetworkPolicy
from kohakuterrarium.browser.network.proxy import EgressRecord

PRIVATE_REASON = "address 10.0.0.5 is private (set allow_private to permit)"


def record(host, port=80, blocked=True, code="blocked_host", address=None, detail=""):
    return EgressRecord(host, port, "GET", blocked, code, address, detail)


@pytest.mark.parametrize(
    "url,expected",
    [
        ("http://Example.TEST/a", ("example.test", 80)),
        ("https://example.test/", ("example.test", 443)),
        ("http://example.test:8080/", ("example.test", 8080)),
        ("http://[::1]:9/", ("::1", 9)),
        ("about:blank", ("", 0)),
        ("http://example.test:99999/", ("", 0)),
        ("not a url", ("", 0)),
    ],
)
def test_endpoint_of(url, expected):
    assert endpoint_of(url) == expected


def test_blocked_hops_keep_only_blocked_records_on_the_chain():
    records = [
        record("a.test"),
        record("b.test", blocked=False, code="ok"),
        record("b.test"),
        record("b.test", port=81),
        record("c.test"),
    ]
    hops = blocked_hops(records, ["http://a.test/", "http://b.test/x", "about:blank"])
    assert hops == [records[0], records[2]]


@pytest.mark.parametrize(
    "hop,note",
    [
        (record("a.test"), ""),
        (record("a.test", 81), " (it led to a.test:81)"),
        (record("b.test"), " (it led to b.test)"),
    ],
    ids=["itself", "other_port", "other_host"],
)
def test_hop_note_names_where_the_load_led(hop, note):
    assert hop_note(hop, "http://a.test/") == note


@pytest.mark.parametrize(
    "recorded,detail,asked,expected",
    [
        ("upstream", "", "upstream", "could not connect to a.test"),
        ("upstream", "no answer", "upstream", "could not connect to a.test: no answer"),
        ("resolve_failed", "", "resolve_failed", "could not resolve a.test"),
        ("upstream", "", "resolve_failed", ""),
        ("upstream", "", None, ""),
        ("blocked_host", "", "blocked_host", ""),
    ],
)
def test_unreachable_needs_a_matching_record_and_code(
    recorded, detail, asked, expected
):
    records = [record("a.test", blocked=False, code=recorded, detail=detail)]
    assert unreachable(records, "http://a.test/", asked) == expected
    assert unreachable(records, "http://b.test/", asked) == ""


@pytest.mark.parametrize(
    "rules,refused,reason",
    [
        ({"block_hosts": ("a.test",)}, record("a.test"), "a.test is in block_hosts"),
        ({}, record("a.test", address="10.0.0.5"), PRIVATE_REASON),
        (
            {"block_hosts": ("a.test",), "external_check": lambda host, port: "nope"},
            record("a.test", address="10.0.0.5"),
            PRIVATE_REASON,
        ),
        (
            {},
            record("127.0.0.1", 8000),
            "address 127.0.0.1 is loopback (set allow_loopback to permit)",
        ),
        (
            {"allow_loopback": True, "external_check": lambda host, port: "closed"},
            record("127.0.0.1", 81),
            "127.0.0.1 denied: closed",
        ),
        (
            {"allow_loopback": True, "external_check": lambda host, port: "closed"},
            record("a.test", 81, address="127.0.0.1"),
            "a.test denied: closed",
        ),
        ({}, record("a.test", code="gone"), "gone"),
    ],
    ids=[
        "host",
        "address",
        "address_first",
        "literal",
        "external_literal",
        "external_name",
        "allowed_again",
    ],
)
def test_blocked_reason_names_the_rule_that_refused(rules, refused, reason):
    assert blocked_reason(refused, NetworkPolicy(**rules)) == reason
