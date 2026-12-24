"""Where a secret may be typed, how its value is found, and that no text shows it."""

import pytest

from kohakuterrarium.browser.secrets import SecretStore, parse_origin, web_origin
from kohakuterrarium.errors import ConfigError, NotFoundError

SHOP = "https://shop.test"


def spec(variable: str, *origins: str) -> dict:
    """One secret's configuration: its environment variable and origins."""
    return {"env": variable, "origins": list(origins or (SHOP,))}


@pytest.fixture
def env(monkeypatch):
    for name in ("KT_T_PW", "KT_T_LONG"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("https://Shop.Test", "https://shop.test"),
        (" https://shop.test/ ", "https://shop.test"),
        ("https://shop.test:443", "https://shop.test"),
        ("http://shop.test:80", "http://shop.test"),
        ("http://127.0.0.1:8080", "http://127.0.0.1:8080"),
        ("https://Bücher.example", "https://xn--bcher-kva.example"),
        ("http://[::1]:3000", "http://[::1]:3000"),
    ],
)
def test_parse_origin_normalises_scheme_host_and_port(raw, expected):
    assert parse_origin(raw) == expected


@pytest.mark.parametrize(
    "bad",
    [
        "shop.test",
        "ftp://shop.test",
        "https://",
        "https://shop.test/login",
        "https://shop.test/?a=1",
        "https://shop.test#x",
        "https://user:pw@shop.test",
        "https://*.shop.test",
        "*",
        "https://shop.test:99999",
        "https://shop.test:x",
        "https://bad host.test",
        "",
        3,
        None,
    ],
)
def test_parse_origin_rejects_anything_but_an_origin(bad):
    with pytest.raises(ConfigError):
        parse_origin(bad)


def test_web_origin_of_page_urls():
    assert web_origin("https://Shop.test:443/a/b?c#d") == "https://shop.test"
    assert web_origin("http://u:p@127.0.0.1:8080/x") == "http://127.0.0.1:8080"
    for url in ("about:blank", "about:srcdoc", "data:text/html,x", "blob:x", "", "::"):
        assert web_origin(url) is None, url


@pytest.mark.parametrize(
    "name,bad",
    [
        ("pw", "env:PW"),
        ("pw", {"env": "PW"}),
        ("pw", {"env": "PW", "origins": []}),
        ("pw", {"env": "PW", "origins": SHOP}),
        ("pw", {"env": "PW", "origins": [f"{SHOP}/login"]}),
        ("pw", {"env": "env:PW", "origins": [SHOP]}),
        ("pw", {"env": "1PW", "origins": [SHOP]}),
        ("pw", {"origins": [SHOP]}),
        ("pw", {"env": "PW", "origins": [SHOP], "extra": 1}),
        ("bad name", spec("X")),
        ("", spec("X")),
    ],
)
def test_a_wrong_spec_is_an_error_naming_its_secret(name, bad):
    with pytest.raises(ConfigError) as info:
        SecretStore({name: bad})
    assert repr(name) in str(info.value)


def test_a_secret_is_allowed_only_into_its_origins():
    store = SecretStore(
        {"pw": spec("KT_T_PW", "https://Shop.test:443/", "http://localhost:3000")}
    )
    assert store.allows("pw", "https://shop.test")
    assert store.allows("pw", "http://localhost:3000")
    for other in ("http://shop.test", "https://evil.test", "http://localhost", None):
        assert not store.allows("pw", other), other
    assert not store.allows("nope", "https://shop.test")


def test_a_value_is_read_when_it_is_needed(env):
    store = SecretStore({"pw": spec("KT_T_PW")})
    for value in ("first-value", "second-value"):
        env.setenv("KT_T_PW", value)
        assert store.resolve("pw") == value
        assert store.redact("first-value second-value") == (
            "first-value second-value".replace(value, "[secret:pw]")
        )


@pytest.mark.parametrize(
    "name,value,error",
    [
        ("other", "long-enough", NotFoundError),
        ("pw", None, ConfigError),
        ("pw", "", ConfigError),
        ("pw", "a1b", ConfigError),
    ],
    ids=["unknown", "unset", "empty", "too_short_to_redact"],
)
def test_an_unusable_value_names_the_secret_and_not_the_value(env, name, value, error):
    if value is not None:
        env.setenv("KT_T_PW", value)
    with pytest.raises(error) as info:
        SecretStore({"pw": spec("KT_T_PW")}).resolve(name)
    assert repr(name) in str(info.value)
    assert not value or value not in str(info.value)


@pytest.mark.parametrize(
    "secret,text,expected",
    [
        ("hunter22", "pw=hunter22, hunter22x", "pw=[secret:pw], [secret:pw]x"),
        ("a1b2", "a1b2 a1b", "[secret:pw] a1b"),
        ("a1b", "a1b", "a1b"),
        ("a.b*c(d)", "axbxc a.b*c(d)", "axbxc [secret:pw]"),
        ("secret", "a secret b", "a [secret:pw] b"),
        (
            "p@ss word",
            "p=p%40ss%20word p%40ss+word p@ss word",
            "p=[secret:pw] [secret:pw] [secret:pw]",
        ),
        (
            'Pa"ss\\word-42',
            'note: "Pa\\"ss\\\\word-42: x" {"v": "Pa\\"ss\\\\word-42"}',
            'note: "[secret:pw]: x" {"v": "[secret:pw]"}',
        ),
        ("it's-secret", "'it''s-secret'", "'[secret:pw]'"),
        ("pässword", "p\\u00e4ssword pässword", "[secret:pw] [secret:pw]"),
        (None, "plain text", "plain text"),
    ],
    ids=[
        "every_one",
        "four_characters",
        "three_characters",
        "metacharacters",
        "own_marker",
        "url",
        "json",
        "yaml",
        "ascii_json",
        "nothing",
    ],
)
def test_redact_covers_every_spelling_of_a_value(env, secret, text, expected):
    if secret:
        env.setenv("KT_T_PW", secret)
    assert SecretStore({"pw": spec("KT_T_PW")}).redact(text) == expected


def test_redact_prefers_the_longer_of_two_values(env):
    env.setenv("KT_T_PW", "pass")
    env.setenv("KT_T_LONG", "password123")
    store = SecretStore({"pw": spec("KT_T_PW"), "long": spec("KT_T_LONG")})
    assert store.redact("password123 / pass") == "[secret:long] / [secret:pw]"


def test_redact_hides_extra_values_and_keeps_the_name_of_a_known_one(env):
    env.setenv("KT_T_PW", "hunter22")
    store = SecretStore({"pw": spec("KT_T_PW")})
    text = "typed s3cret! and hunter22 and ab and q%26a%3D1"
    assert store.redact(text, extra=["s3cret!", "ab", "", "hunter22", "q&a=1"]) == (
        "typed [redacted] and [secret:pw] and ab and [redacted]"
    )
