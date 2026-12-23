"""What the shared auth dependencies ask of a request."""

import pytest
from fastapi.dependencies.utils import get_dependant

from kohakuterrarium.api.auth.dependencies import (
    get_current_user,
    get_optional_user,
    require_operator,
    verify_admin_token,
)
from kohakuterrarium.api.auth.host_paths import get_host_paths
from kohakuterrarium.api.deps import get_service, resolve_request_session_dir


def _declared(dependant) -> list[str]:
    own = [
        field.name
        for kind in ("path", "query", "header", "cookie", "body")
        for field in getattr(dependant, f"{kind}_params")
    ]
    return own + [name for sub in dependant.dependencies for name in _declared(sub)]


@pytest.mark.parametrize(
    "dependency",
    [
        get_optional_user,
        get_current_user,
        verify_admin_token,
        require_operator,
        get_host_paths,
        get_service,
        resolve_request_session_dir,
    ],
)
def test_a_dependency_of_nearly_every_route_declares_no_parameter(dependency):
    """Each would be prepared once per route, at the first request of a server."""
    assert _declared(get_dependant(path="/", call=dependency)) == []
