"""The website and GitHub for a trial: static files below ``redirects.txt``.

``/srv/<stage>/index`` holds the ``package-index`` branch and ``/srv/<stage>/releases`` the
releases as ``<tag>/<file>``. ``/stage/<name>`` changes the stage, so a trial can publish a
new release, or files somebody tampered with, under the same address.
"""

import re
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FILES = Path("/srv")
HOSTS = {
    r"https://github\.com/[^/]+/[^/]+/releases/download": "http://github.test/releases",
    r"https://raw\.githubusercontent\.com/[^/]+/[^/]+/package-index": "http://github.test/index",
}


def rules(path: Path) -> list[tuple[re.Pattern[str], str]]:
    """The lines of a Cloudflare ``_redirects`` file, for the hosts of the trial."""
    found = []
    for line in path.read_text(encoding="utf-8").splitlines():
        source, target, _status = line.split()
        for host, local in HOSTS.items():
            target = re.sub(host, local, target)
        pattern = re.sub(r":(\w+)", r"(?P<\1>[^/]+)", source)
        pattern = pattern.replace("*", "(?P<splat>.*)")
        found.append((re.compile(pattern), re.sub(r":(\w+)", r"\\g<\1>", target)))
    return found


class Handler(SimpleHTTPRequestHandler):
    stage = ""
    rules: list[tuple[re.Pattern[str], str]] = []

    def do_GET(self) -> None:
        if self.path.startswith("/stage/"):
            Handler.stage = self.path.removeprefix("/stage/")
            return self._empty(204)
        if self.headers.get("Host", "").startswith("site.test"):
            for pattern, target in self.rules:
                if match := pattern.fullmatch(self.path):
                    return self._empty(302, match.expand(target))
            return self._empty(404)
        return super().do_GET()

    def _empty(self, status: int, location: str = "") -> None:
        self.send_response(status)
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def translate_path(self, path: str) -> str:
        return str(FILES / Handler.stage) + path.replace("%7E", "~")


if __name__ == "__main__":
    Handler.stage, Handler.rules = sys.argv[1], rules(Path(sys.argv[2]))
    ThreadingHTTPServer(("", 80), Handler).serve_forever()
