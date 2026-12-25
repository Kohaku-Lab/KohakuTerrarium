"""A web server on this Mac alone."""

from http.server import ThreadingHTTPServer
from socketserver import TCPServer


class LocalServer(ThreadingHTTPServer):
    """It does not look up the name of its address, at which macOS asks the user
    whether this program may find devices on the local network."""

    def __init__(self, port: int, answers) -> None:
        super().__init__(("127.0.0.1", port), answers)

    def server_bind(self) -> None:
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]
