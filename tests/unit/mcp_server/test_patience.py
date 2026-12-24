import pytest

from kohakuterrarium.mcp_server.patience import Patience

ENDED = {"tunnel_state": "reconnecting", "public_ready": False}
AGAIN = {"tunnel_state": "connecting", "public_ready": False}


def _looked(at, ready=False):
    return {
        "tunnel_state": "online" if ready else "connecting",
        "public_checked_at": at,
        "public_ready": ready,
    }


@pytest.mark.parametrize(
    ("tunnel", "records", "over_at"),
    [
        pytest.param("external", [(0, AGAIN), (60, AGAIN)], None, id="no look yet"),
        pytest.param(
            "external",
            [(0, _looked(1)), (2, _looked(1)), (4, _looked(1))],
            None,
            id="one look read three times",
        ),
        pytest.param(
            "external",
            [(0, _looked(1)), (2, _looked(2)), (4, _looked(3))],
            4,
            id="three looks",
        ),
        pytest.param(
            "ngrok",
            [(0, _looked(1)), (1, _looked(2)), (2, _looked(3)), (15, _looked(4))],
            15,
            id="a program gets time to connect",
        ),
        pytest.param(
            "cloudflare",
            [(0, ENDED), (0.1, ENDED), (1, AGAIN), (2, ENDED), (4, AGAIN), (5, ENDED)],
            5,
            id="a program that ends again and again",
        ),
        pytest.param(
            "ngrok",
            [(0, ENDED), (8, ENDED), (15, ENDED)],
            15,
            id="a program that cannot be started",
        ),
    ],
)
def test_when_a_start_stops_waiting(tunnel, records, over_at):
    """Too early, and a tunnel that connects slowly is reported as broken; too late,
    and the user waits for an address that is not there."""
    patience = Patience(tunnel)
    over = (now for now, record in records if patience.is_over(record, now))
    assert next(over, None) == over_at
