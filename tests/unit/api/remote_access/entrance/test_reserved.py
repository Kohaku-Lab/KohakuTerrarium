import pytest

from kohakuterrarium.api.remote_access.entrance.reserved import reserved_subject


@pytest.mark.parametrize(
    "method, path, subject",
    [
        ("GET", "/api/remote-access", "remote_access"),
        ("GET", "/api/remote-access/", "remote_access"),
        ("GET", "/api/remote-access/selfish", "remote_access"),
        ("GET", "/api/remote-access/self", None),
        ("POST", "/api/remote-access/self/leave", None),
        ("GET", "/api/auth/users", "accounts"),
        ("POST", "/api/auth/socket-ticket", "accounts"),
        ("GET", "/api/auth/tokens", None),
        ("DELETE", "/api/auth/tokens/3", "accounts"),
        ("GET", "/api/settings/keys", None),
        ("DELETE", "/api/settings/keys/openai", "keys"),
        ("POST", "/api/settings/backends/x/models", None),
        ("DELETE", "/api/settings/backends/x", "keys"),
        ("GET", "/api/settings/config-files/api_keys/content", "keys"),
        ("GET", "/api/setup", None),
        ("POST", "/api/setup/connect", "keys"),
        ("POST", "/api/setup/start", None),
        ("GET", "/api/app/state", None),
        ("POST", "/api/app/update", "updates"),
        ("WS", "/ws/app/update", "updates"),
        ("POST", "/api/sessions/x/creatures/y/chat", None),
    ],
)
def test_the_table_keeps_what_it_names(method, path, subject):
    assert reserved_subject(method, path) == subject
