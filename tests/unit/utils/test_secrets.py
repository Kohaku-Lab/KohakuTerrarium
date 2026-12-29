"""Unit tests for :mod:`kohakuterrarium.utils.secrets`."""

import logging

import pytest

from kohakuterrarium.utils.logging import extra_fields
from kohakuterrarium.utils.secrets import (
    MASKED,
    MAYBE,
    find_secret,
    hide_logins,
    mask_secrets,
)

KEYS = [
    "sk-" + "aB3" * 10,
    "sk-ant-api03-" + "aB3_" * 10,
    "ghp_" + "a1" * 18,
    "github_pat_" + "a1" * 25,
    "glpat-" + "a1" * 12,
    "hf_" + "aB" * 17,
    "AKIA" + "A1B2" * 4,
    "AIza" + "a" * 35,
    "xoxb-" + "1234567890-" * 3,
]


@pytest.mark.parametrize("key", KEYS)
def test_a_known_key_is_masked_and_the_rest_stays(key):
    text, found = mask_secrets(f"before {key} after")
    assert found == MASKED
    assert text == f"before {key[:4]}...[masked] after"


def test_a_private_key_is_masked_as_a_whole_also_when_cut_off():
    body = "-----BEGIN RSA PRIVATE KEY-----\nMIIabc\nxyz"
    whole = f"a\n{body}\n-----END RSA PRIVATE KEY-----\nb"
    assert mask_secrets(whole) == (
        "a\n-----BEGIN RSA PRIVATE KEY----- [masked]\nb",
        MASKED,
    )
    assert "MIIabc" not in mask_secrets(body)[0]


@pytest.mark.parametrize(
    "text",
    [
        "password = hunter22",
        "API_KEY: abcdef123",
        "token is abcdefgh",
        "密碼：abcd1234",
    ],
)
def test_what_only_looks_like_a_password_stays_and_is_reported(text):
    assert mask_secrets(text) == (text, MAYBE)
    assert find_secret(text) == MAYBE


@pytest.mark.parametrize(
    "text",
    [
        "",
        "the password field is at the top",
        "commit 2107ef613f0c8a7e5b1d2c3f4a5b6c7d8e9f0a1b",
        "tokens: 1200",
        "sk-learn is a library",
        "task-force-one-two-three-four-five",
    ],
)
def test_ordinary_text_is_left_alone(text):
    assert mask_secrets(text) == (text, "")


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("https://user:pw@host/x.git", "https://host/x.git"),
        ("https://ghp_key@host/x.git", "https://host/x.git"),
        ("ssh://user:pw@host/x", "ssh://host/x"),
        ("a https://u:p@one/x, b HTTPS://u:p@two", "a https://one/x, b HTTPS://two"),
        ("https://u:p@host/@scope/x", "https://host/@scope/x"),
        # Written without the escapes that an address needs.
        ("https://user:p@ss@host/x", "https://host/x"),
        ("https://user:p/a#s?s@host/x", "https://host/x"),
        (
            "https://host/x?private_token=abc&b=1",
            "https://host/x?private_token=****&b=1",
        ),
        # Nothing in these opens anything.
        ("ssh://git@host/x.git", "ssh://git@host/x.git"),
        ("git@host:x/y.git", "git@host:x/y.git"),
        ("https://host:8080/@scope/x?mail=a@b", "https://host:8080/@scope/x?mail=a@b"),
        ("http://[::1]:80/@x", "http://[::1]:80/@x"),
        ('["https://host","a@b.c"]', '["https://host","a@b.c"]'),
        ("git+ssh://git@host/x x://a", "git+ssh://git@host/x x://a"),
    ],
)
def test_an_address_is_shown_without_its_login(text, shown):
    assert hide_logins(text) == shown


@pytest.mark.timeout(120)
@pytest.mark.parametrize(
    "piece",
    ["a", "a://", "a://b:c", "a://b:1/", "://@", "a@b ", "?a", '"token" ', "token ="],
)
@pytest.mark.parametrize("end", ["", "@"])
def test_a_long_text_takes_no_longer_than_its_length(piece, end):
    """Every line of the log goes through here, also one with words of a stranger: with
    the square of the length one of them stops the server for minutes."""
    text = piece * (1_000_000 // len(piece)) + end
    for look in (hide_logins, mask_secrets, find_secret):
        look(text)
    assert extra_fields(logging.makeLogRecord({"client_name": text}))
