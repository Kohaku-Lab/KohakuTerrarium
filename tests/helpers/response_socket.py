"""A scripted Responses WebSocket, for a session or for a whole provider."""

from typing import Any

from kohakuterrarium.llm.responses.ws import ResponsesWSSession


class Ev:
    """An event of the server, read by attribute the way the SDK gives it."""

    def __init__(self, **fields: Any):
        self.__dict__.update(fields)


def completed(resp_id: str = "r1", call_ids: Any = (), usage: Any = None) -> Ev:
    output = [Ev(type="function_call", call_id=name) for name in call_ids]
    response = Ev(id=resp_id, output=output, usage=usage)
    return Ev(type="response.completed", response=response)


def said(words: str, kind: str = "output_text") -> Ev:
    return Ev(type=f"response.{kind}.delta", delta=words)


def called(name: str) -> Ev:
    item = Ev(type="function_call", call_id=name, name=name, arguments="{}")
    return Ev(type="response.output_item.done", item=item)


class Socket:
    """Answers each request with the next script; an exception in it is raised."""

    def __init__(self, *scripts: list[Any]):
        self.scripts = list(scripts)
        self.sent: list[dict[str, Any]] = []
        self.send_attempts = 0
        self.send_exc: BaseException | None = None
        self.closed = False

    async def enter(self) -> "Socket":
        return self

    async def send(self, event: dict[str, Any]) -> None:
        self.send_attempts += 1
        if self.send_exc is not None:
            failure, self.send_exc = self.send_exc, None
            raise failure
        self.sent.append(event)

    def __aiter__(self) -> Any:
        script = self.scripts.pop(0) if self.scripts else []

        async def events() -> Any:
            for event in script:
                if isinstance(event, BaseException):
                    raise event
                yield event

        return events()

    async def close(self) -> None:
        self.closed = True


class SocketClient:
    """An SDK client with one socket; ``over_http`` is the last request beside it."""

    def __init__(self) -> None:
        self.connection = Socket()
        self.connect_exc: Exception | None = None
        self.connect_calls = 0
        self.connect_kwargs: dict[str, Any] | None = None
        self.over_http: dict[str, Any] | None = None
        self.responses = Ev(
            connect=self._connect, create=self._create, connection=self.connection
        )
        self.chat = Ev(completions=Ev(create=self._create))

    def with_options(self, **_options: Any) -> "SocketClient":
        return self

    def _connect(self, **kwargs: Any) -> Socket:
        self.connect_calls += 1
        if self.connect_exc is not None:
            raise self.connect_exc
        self.connect_kwargs = kwargs
        self.connection.closed = False
        return self.connection

    async def _create(self, **kwargs: Any) -> Any:
        self.over_http = kwargs

        async def events() -> Any:
            if "input" in kwargs:
                yield completed()

        return events()


MESSAGES = [
    {"role": "system", "content": "SYS"},
    {"role": "user", "content": "hi"},
]


def over_ws(provider: Any, *scripts: list[Any]) -> tuple[SocketClient, Socket]:
    """Give the provider a client whose socket reads one script for each turn."""
    provider._client = client = SocketClient()
    client.connection.scripts = list(scripts)
    return client, client.connection


async def turn(provider: Any, messages: Any = MESSAGES, **options: Any) -> list[str]:
    return [chunk async for chunk in provider.chat(messages, **options)]


USER1 = {"role": "user", "content": [{"type": "input_text", "text": "hi"}]}
ASSIST1 = {"role": "assistant", "content": [{"type": "output_text", "text": "yo"}]}
USER2 = {"role": "user", "content": [{"type": "input_text", "text": "next"}]}


class Session:
    """A socket session that opens the given sockets in turn, then empty ones."""

    def __init__(self, *sockets: Socket, **options: Any):
        self.sockets = list(sockets) or [Socket()]
        self.opened = 0
        self.ws = ResponsesWSSession(self._open, **options)

    def _open(self) -> Socket:
        self.opened += 1
        if self.opened > len(self.sockets):
            self.sockets.append(Socket())
        return self.sockets[self.opened - 1]

    async def run(self, items: list[Any], base: Any = None, **options: Any) -> list:
        """One turn; a whole history is sent with ``PAIRED`` before it."""
        stream = self.ws.stream_turn(
            base or {"model": "m"}, items, lambda whole: ["PAIRED", *whole], **options
        )
        return [event async for event in stream]
