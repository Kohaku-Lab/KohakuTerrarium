"""A marketplace on a loopback port."""

import functools
import json
import threading
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

from tests.helpers.packages.git_tree import Tree
from tests.helpers.network.local_http import LocalHTTPServer


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_args) -> None:
        pass


def announce(folder: Path, packages: list[dict]) -> None:
    """Let the marketplace of :func:`offers` list ``packages`` from now on."""
    # JSON is YAML too.
    (folder / "market" / "registry.yaml").write_text(
        json.dumps({"packages": packages}), encoding="utf-8"
    )


@contextmanager
def offers(folder: Path, packages: list[dict]):
    """The address of a marketplace that lists ``packages``."""
    site = folder / "market"
    site.mkdir()
    announce(folder, packages)
    server = LocalHTTPServer(
        ("127.0.0.1", 0), functools.partial(_Quiet, directory=str(site))
    )
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/registry.yaml"
    finally:
        server.shutdown()
        server.server_close()


@contextmanager
def market(folder: Path, name: str, files: dict[str, str], description: str = ""):
    """The address of a marketplace that offers ``@name`` in version 1.0.0."""
    # ``kt install`` takes an address for git when it ends in ``.git``.
    package = Tree(folder / f"{name}.git")
    for path, text in files.items():
        package.write(path, text)
    package.commit()
    package.git("tag", "v1.0.0")
    entry = {
        "name": name,
        "description": description,
        "repo": package.root.as_uri(),
        "versions": [{"tag": "v1.0.0"}],
    }
    with offers(folder, [entry]) as address:
        yield address
