"""What of a config counts as a secret, and what a person reads instead."""

import pytest

from kohakuterrarium.core.config.secrets.fields import names_secret
from kohakuterrarium.core.config.secrets.marks import as_variables, fill, hide


@pytest.mark.parametrize(
    ("name", "secret"),
    [
        ("api_key", True),
        ("apiKey", True),
        ("OPENAI_API_KEY", True),
        ("--api-key", True),
        ("bot_token", True),
        ("bot_tokens", True),
        ("smtp_password", True),
        ("Authorization", True),
        ("client_secret", True),
        ("api_key_env", False),
        ("token_file", False),
        ("max_tokens", False),
        ("token_limit", False),
        ("tokenizer", False),
        ("session_key", False),
        ("secretary", False),
    ],
)
def test_a_name_says_whether_its_value_is_secret(name, secret):
    assert names_secret(name) is secret


# A wrong ``True`` costs a harmless value in an export, a wrong ``False`` gives a key away.
SHOWN = [
    ({"api_key": "abc"}, {"api_key": "#"}),
    ({"api_key": ""}, None),
    ({"api_key": "${KEY}"}, None),
    ({"headers": {"Authorization": "Bearer ${KEY}"}}, None),
    (
        {"headers": {"X-Team": "abc", "Accept": "text/html"}},
        {"headers": {"X-Team": "#", "Accept": "text/html"}},
    ),
    ({"env": {"NOTION": "abc", "DEBUG": "1"}}, {"env": {"NOTION": "#", "DEBUG": "1"}}),
    ({"args": ["--token", "abc", "x"]}, {"args": ["--token", "#", "x"]}),
    ({"args": ["--token=abc"]}, {"args": ["--token= #"]}),
    ({"args": ["-e", "MAIL_PASSWORD=abc"]}, {"args": ["-e", "MAIL_PASSWORD= #"]}),
    ({"args": ["--token", "--verbose"]}, None),
    ({"url": "https://me:abc@host/x"}, {"url": "https://host/x #"}),
    ({"url": "https://host/x?token=abc"}, {"url": "https://host/x?token=**** #"}),
    ({"url": "http://localhost:8000/v1"}, None),
    ({"credentials": {"user": "me"}}, {"credentials": {"user": "#"}}),
    ({"bot_tokens": ["abc", "def"]}, {"bot_tokens": ["#", "#"]}),
    (
        {"options": {"text": "use sk-abcdefghijklmnopqrstuvwx"}},
        {"options": {"text": "use sk-a...[masked] #"}},
    ),
    ({"system_prompt": "https://me:abc@host/x"}, None),
]


@pytest.mark.parametrize(("config", "shown"), SHOWN)
def test_a_secret_leaves_a_config_and_comes_back(config, shown):
    kept = {}

    def keep(place, text):
        kept[str(len(kept))] = text
        return str(len(kept) - 1)

    def plain(value):
        if isinstance(value, dict):
            return {key: plain(one) for key, one in value.items()}
        if isinstance(value, list):
            return [plain(one) for one in value]
        for name in kept:
            value = value.replace(f"[kept out of this file: {name}]", "#")
        return value

    hidden = hide(config, keep)
    assert plain(hidden) == (shown or config)
    assert hide(hidden, keep) is hidden
    assert fill(hidden, lambda place, name: kept[name]) == (config, {})


def test_a_recipe_names_a_variable_for_each_secret():
    entry = {
        "tools": [{"name": "web", "options": {"api_key": "abc", "limit": 3}}],
        "mcp_servers": [
            {"name": "notes", "env": {"NOTES_KEY": "abc"}, "args": ["--token=abc"]},
            {"name": "shop", "url": "https://me:abc@host/x"},
        ],
    }
    assert as_variables(hide(entry)) == as_variables(entry)
    assert as_variables(entry) == {
        "tools": [
            {"name": "web", "options": {"api_key": "${WEB_API_KEY}", "limit": 3}}
        ],
        "mcp_servers": [
            {
                "name": "notes",
                "env": {"NOTES_KEY": "${NOTES_KEY}"},
                "args": ["--token=${NOTES_TOKEN}"],
            },
            {"name": "shop", "url": "https://host/x"},
        ],
    }
