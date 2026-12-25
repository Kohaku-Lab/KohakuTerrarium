"""``packaging/fetching.py``: a server that is away does not stop a release."""

import hashlib
import threading
import tomllib
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

import pytest

from tests.helpers.network.local_http import LocalHTTPServer
from tests.helpers.network.ports import free_port
from tests.helpers.scripts import ROOT, load_script

fetching = load_script("packaging/fetching.py")
build = load_script("packaging/android/programs/build.py")

FILE = b"the archive"
SHA256 = hashlib.sha256(FILE).hexdigest()
SOURCES = ROOT / "packaging/android/programs/sources.toml"


@pytest.fixture
def mirror():
    """An address below which ``/right``, ``/other`` and ``/cut`` answer, ``/late`` from
    its second question on; and what was asked."""
    asked = []

    class Answers(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            if self.path == "/late" and asked.count("/late") == 1:
                return self.send_error(503)
            data = b"a page of a proxy" if self.path == "/other" else FILE
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data[:3] if self.path == "/cut" else data)

        def log_message(self, *_args):
            pass

    server = LocalHTTPServer(("127.0.0.1", 0), Answers)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", asked
    server.shutdown()
    server.server_close()


def test_a_file_comes_from_the_first_address_that_gives_the_right_one(mirror, capsys):
    at, asked = mirror
    refused = f"http://127.0.0.1:{free_port()}/right"
    urls = [refused, f"{at}/other", f"{at}/cut", f"{at}/right"]
    assert fetching.fetch("musl", urls, SHA256, pause=0) == FILE
    assert asked == ["/other", "/cut", "/right"]
    assert "gives another file, sha256" in capsys.readouterr().out
    # One that answers only later is asked again, one that gives something else is not.
    asked.clear()
    urls = [f"{at}/other", f"{at}/late"]
    assert fetching.fetch("musl", urls, SHA256, pause=0) == FILE
    assert asked == ["/other", "/late", "/late"]


def test_a_file_that_nobody_gives_is_named_with_every_address(mirror):
    at, _asked = mirror
    urls = [f"http://127.0.0.1:{free_port()}/right", f"{at}/other"]
    with pytest.raises(SystemExit) as stopped:
        fetching.fetch("musl", urls, SHA256, pause=0)
    said = str(stopped.value)
    assert said.startswith("musl could not be fetched")
    assert all(url in said for url in urls)


def test_a_kept_archive_of_another_version_is_fetched_anew(mirror, tmp_path):
    """The cache of the workflow may bring the archives of the version before."""
    at, asked = mirror
    source = {"name": "musl", "urls": [f"{at}/right?musl.tar.gz"], "sha256": SHA256}
    (tmp_path / "musl.tar.gz").write_bytes(b"of the version before")
    for _time in range(2):
        assert build.fetch(source, tmp_path).read_bytes() == FILE
    assert len(asked) == 1


def test_every_source_of_the_programs_has_a_second_server():
    pinned = tomllib.loads(SOURCES.read_text(encoding="utf-8"))
    for source in pinned["source"]:
        assert len({urlsplit(url).netloc for url in source["urls"]}) > 1, source["name"]
