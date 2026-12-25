import pytest

from tests.unit.session.readonly.files import closed_session


@pytest.fixture
def session(tmp_path):
    """A closed session file whose name needs quoting in a URI."""
    return closed_session(tmp_path / "s %20 #.kohakutr")
