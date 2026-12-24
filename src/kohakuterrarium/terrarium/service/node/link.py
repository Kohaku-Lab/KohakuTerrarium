"""How node calls look on a link: values with bytes, and errors that keep their type."""

import base64
from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.utils.file.computer import computer_refusal

NAMESPACE = "terrarium.node"

_BYTES = "$bytes"


class CreatureNotHostedHere(KeyError):
    """The asked node does not host the creature; its home has to be found again."""


class NodeFailedError(KTError, RuntimeError):
    """An operation failed on its node with an error this side cannot name."""


class NodeLostError(KTError, ConnectionError):
    """The node of a running stream or call is gone; ``node`` names it where known."""

    def __init__(self, message: str = "", *, node: str = "") -> None:
        super().__init__(message)
        self.node = node


_OTHER_ERRORS: dict[str, type[Exception]] = {
    cls.__name__: cls
    for cls in (
        CreatureNotHostedHere,
        FileNotFoundError,
        KeyError,
        LookupError,
        PermissionError,
        RuntimeError,
        TimeoutError,
        TypeError,
        ValueError,
    )
}


def pack_value(value: Any) -> Any:
    """``value`` with the ``bytes`` inside a dict made fit for the link."""
    if isinstance(value, bytes):
        return {_BYTES: base64.b64encode(value).decode("ascii")}
    if isinstance(value, dict) and any(isinstance(v, bytes) for v in value.values()):
        return {
            key: pack_value(item) if isinstance(item, bytes) else item
            for key, item in value.items()
        }
    return value


def unpack_value(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    if set(value) == {_BYTES}:
        return base64.b64decode(value[_BYTES], validate=True)
    if any(isinstance(v, dict) and set(v) == {_BYTES} for v in value.values()):
        return {
            key: (
                unpack_value(item)
                if isinstance(item, dict) and set(item) == {_BYTES}
                else item
            )
            for key, item in value.items()
        }
    return value


def _is_plain(value: Any) -> bool:
    if value is None or isinstance(value, (str, int, float, bool)):
        return True
    if isinstance(value, dict):
        return all(isinstance(k, str) and _is_plain(v) for k, v in value.items())
    return isinstance(value, (list, tuple)) and all(_is_plain(v) for v in value)


def _framework_errors() -> dict[str, type[Exception]]:
    found: dict[str, type[Exception]] = {}
    waiting: list[type[Exception]] = [KTError]
    while waiting:
        cls = waiting.pop()
        found.setdefault(cls.__name__, cls)
        waiting.extend(cls.__subclasses__())
    return found


def _bare(cls: type[Exception], message: str) -> Exception:
    """An error of ``cls`` with this text, without what its own constructor asks for."""
    maker: type = cls
    # ``__base__`` leads to the builtin class that decides the layout of ``cls``.
    while "__new__" not in vars(maker):
        maker = maker.__base__
    error = maker.__new__(cls, message)
    BaseException.__init__(error, message)
    return error


def pack_error(exc: BaseException) -> dict[str, Any]:
    """An error as data: its class name, its text and its plain attributes."""
    exc = computer_refusal(exc) or exc
    names = [cls.__name__ for cls in type(exc).__mro__ if issubclass(cls, Exception)]
    text = str(exc)
    if isinstance(exc, KeyError) and exc.args and not isinstance(exc, KTError):
        text = str(exc.args[0])
    return {
        "types": names,
        "message": text,
        "state": {k: v for k, v in vars(exc).items() if _is_plain(v)},
    }


def unpack_error(data: Any) -> Exception:
    """The error again: its own class where known here, else its nearest base."""
    if not isinstance(data, dict):
        return NodeFailedError("the node answered with an unreadable error")
    message = str(data.get("message") or "")
    known = {**_OTHER_ERRORS, **_framework_errors()}
    for name in data.get("types") or ():
        cls = known.get(name)
        if cls is None or cls is KTError:
            continue
        error = _bare(cls, message)
        state = data.get("state")
        if isinstance(state, dict):
            vars(error).update(state)
        return error
    return NodeFailedError(message)


__all__ = [
    "NAMESPACE",
    "CreatureNotHostedHere",
    "NodeFailedError",
    "NodeLostError",
    "pack_error",
    "pack_value",
    "unpack_error",
    "unpack_value",
]
