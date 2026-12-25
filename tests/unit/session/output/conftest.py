import pytest

from tests.helpers.creatures.recording import Recording


@pytest.fixture
def record(tmp_path):
    """Open the session file, again after ``end()``, and record an agent into it."""
    opened = []

    def start(agent=None, **options):
        opened.append(Recording(tmp_path / "s.kohakutr", agent, **options))
        return opened[-1]

    yield start
    for one in opened:
        one.end()
