"""
Custom logging module with colored output and comprehensive formatting.

Format: [HH:MM:SS] [module.name] [LEVEL] message
Colors: DEBUG=gray, INFO=green, WARNING=yellow, ERROR=red

Default behavior:
  - Each process writes its own file in ``<config dir>/logs``, made at its first line;
    none is rotated or deleted
  - No stderr output by default, keeps CLI clean
  - Set ``KT_LOG_STDERR=1`` to also log to stderr (for debugging)
  - CLI commands can opt-in via ``enable_stderr_logging`` when the
    terminal is not owned by a full-screen UI
"""

import datetime
import hashlib
import io
import locale
import logging
import os
import re
import stat
import sys
import threading
import time
import traceback
from contextlib import nullcontext, suppress
from pathlib import Path
from typing import IO, Any, cast

from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.kt_logger import KTLogger
from kohakuterrarium.utils.line_writer import LineWriter
from kohakuterrarium.utils.platform.disk_room import tells_full
from kohakuterrarium.utils.secrets import hide_logins
from kohakuterrarium.utils.switches import LOG_STDERR

try:
    import ctypes

    HAS_CTYPES = True
except (
    ImportError
):  # pragma: no cover - ctypes is available on every supported platform
    ctypes = None  # type: ignore[assignment]
    HAS_CTYPES = False

# ANSI color codes
COLORS = {
    "DEBUG": "\033[90m",  # Gray
    "INFO": "\033[92m",  # Green
    "WARNING": "\033[93m",  # Yellow
    "ERROR": "\033[91m",  # Red
    "CRITICAL": "\033[95m",  # Magenta
    "RESET": "\033[0m",
}


# Check if terminal supports colors
def _supports_color() -> bool:
    """Check if the terminal supports ANSI colors."""
    if not hasattr(sys.stdout, "isatty"):
        return False
    if not sys.stdout.isatty():
        return False
    # Windows 10+ supports ANSI, but need to enable it
    if sys.platform == "win32":
        if not HAS_CTYPES:
            return False
        try:
            kernel32 = ctypes.windll.kernel32
            # Enable ANSI escape sequences on Windows
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
            return True
        except Exception as e:
            _ = e  # intentionally suppressed: Windows console mode unsupported
            return False
    return True


SUPPORTS_COLOR = _supports_color()


class FlushingStreamHandler(logging.StreamHandler):
    """StreamHandler that flushes after every emit.

    Also robust against non-ASCII log messages on streams whose underlying
    encoding can't represent them (e.g. Windows ``cp1252`` stderr). Without
    this, logging an LLM response that contains CJK / emoji would raise
    ``UnicodeEncodeError`` mid-stream and abort the request.
    """

    def emit(self, record: logging.LogRecord) -> None:
        """Emit a record, flushing immediately and surviving encoding errors.

        We reimplement the write loop instead of delegating to
        ``super().emit`` because ``logging.StreamHandler.emit`` catches
        *every* ``Exception`` (including ``UnicodeEncodeError``) and
        routes it straight to ``handleError`` — so a fallback wrapped
        around ``super().emit`` could never fire. By doing the format +
        write ourselves we own the exception path and can render an
        ASCII-safe replacement when the stream's encoding can't carry
        the message (e.g. CJK / emoji on a ``cp1252`` Windows console).
        """
        try:
            msg = self.format(record)
            stream = self.stream
            try:
                stream.write(msg + self.terminator)
            except UnicodeEncodeError:
                enc = getattr(stream, "encoding", None) or "ascii"
                safe = (msg + self.terminator).encode(enc, errors="replace").decode(enc)
                stream.write(safe)
            self.flush()
        except RecursionError:  # pragma: no cover - re-raised per stdlib
            raise
        except Exception:
            self.handleError(record)


# What a record has of its own, and what its handlers add to it.
_RECORD_FIELDS = frozenset(logging.makeLogRecord({}).__dict__) | {
    "asctime",
    "kt_forwarded",
    "message",
    "taskName",
}


# Signs that would begin another line, or change what a terminal shows.
_CONTROLS = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def _in_one_line(text: str) -> str:
    return _CONTROLS.sub(lambda sign: repr(sign.group())[1:-1], text)


def extra_fields(record: logging.LogRecord) -> str:
    """What was logged beside the message, as `` [name=value, ...]``, or nothing.

    A value stays in its line, so that none can look like a line of its own.
    """
    extras = [
        _in_one_line(_mask_tokens(f"{key}={value}"))
        for key, value in record.__dict__.items()
        if key not in _RECORD_FIELDS
    ]
    return f" [{', '.join(extras)}]" if extras else ""


class ColoredFormatter(logging.Formatter):
    """Custom formatter that adds colors and structured format."""

    def __init__(self, use_color: bool = True):
        super().__init__()
        self.use_color = use_color and SUPPORTS_COLOR

    def format(self, record: logging.LogRecord) -> str:
        # Time format: HH:MM:SS
        time_str = self.formatTime(record, "%H:%M:%S")

        # Module name: truncate if too long
        module = record.name
        if len(module) > 25:
            module = "..." + module[-22:]

        # Level name: pad to consistent width
        level = record.levelname

        # Base message
        message = _mask_tokens(record.getMessage())

        message += extra_fields(record)

        line = f"[{time_str}] [{module}] [{level}] {message}"
        if self.use_color:
            line = f"{COLORS.get(level, '')}{line}{COLORS['RESET']}"
        if record.exc_info and record.exc_info[0]:
            line = f"{line}\n{self.formatException(record.exc_info)}"
        return line

    def formatException(self, ei: Any) -> str:
        """Format exception with color if enabled."""
        try:
            text = super().formatException(ei)
        except Exception:
            # To hint at a missing module Python imports its package, which may fail.
            where = "".join(traceback.format_tb(ei[2]))
            text = (
                f"Traceback (most recent call last):\n{where}{ei[0].__name__}: {ei[1]}"
            )
        result = _mask_tokens(text)
        if self.use_color:
            return f"{COLORS['ERROR']}{result}{COLORS['RESET']}"
        return result


# Set custom logger class
logging.setLoggerClass(KTLogger)

# Global handler to avoid duplicates
_handler: logging.Handler | None = None


# Patterns we recognise in log messages and mask before emit:
#   ?token=<anything-not-whitespace-quote-or-amp>
#   &token=<same>
#   "token": "<value>"  (single or double quoted, any value)
# We keep the surrounding context so the operator can still see WHERE
# in the log the token would have appeared.
_TOKEN_JSON_RE = re.compile(r'("token"\s*:\s*")[^"]+(")', re.IGNORECASE)
_TOKEN_KV_RE = re.compile(r"(\btoken\s*[=:]\s*)[A-Za-z0-9._-]{8,}", re.IGNORECASE)


def _mask_tokens(text: str) -> str:
    """Replace any token in ``text`` with ``****`` and take logins out of addresses.

    Best-effort regex masking — covers the three shapes the framework
    produces: WS-URL query (``?token=abc``), JSON dumps
    (``"token": "abc"``), and bare ``token=abc`` / ``token: abc``.
    Wider patterns (env-var dumps, raw bearer headers) are not in
    scope; those should never reach log records in the first place.
    """
    text = hide_logins(text)
    text = _TOKEN_JSON_RE.sub(r"\1****\2", text)
    text = _TOKEN_KV_RE.sub(r"\1****", text)
    return text


class _TokenMaskingFilter(logging.Filter):
    """Logging filter that scrubs lab tokens from every emitted record.

    Installed on every framework log handler so a stray
    ``logger.info("connecting to %s", url_with_token)`` cannot leak
    a credential. Cannot be opted out; the cost is two regex passes
    per record which is negligible compared to the I/O of emit.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            # Mask the pre-formatted message if present (KTLogger
            # populates record.msg with a structured dict, but plain
            # logger.info("...") also lands here).
            if isinstance(record.msg, str):
                record.msg = _mask_tokens(record.msg)
            if record.args:
                if isinstance(record.args, tuple):
                    record.args = tuple(
                        _mask_tokens(a) if isinstance(a, str) else a
                        for a in record.args
                    )
                elif isinstance(record.args, dict):
                    record.args = {
                        k: (_mask_tokens(v) if isinstance(v, str) else v)
                        for k, v in record.args.items()
                    }
        except Exception:  # pragma: no cover - defensive
            # Never crash logging — better a leaked token than a crash
            # loop. The formatter masks the parts of a line as well.
            pass
        return True


def log_dir() -> Path:
    """The folder of the log files, which may not exist yet."""
    return config_path() / "logs"


def configure_utf8_stdio(*, log: bool = False) -> None:
    """Best-effort UTF-8 configuration for the standard streams.

    Reconfigures text streams when possible so streamed model output does not
    inherit a legacy Windows console encoding like cp950/cp1252. Piped input keeps
    bytes that are not UTF-8 for ``utils.stdin_line.piped_text`` to read.
    """
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is None:
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    try:
        if not sys.stdin.isatty():
            sys.stdin.reconfigure(encoding="utf-8", errors="surrogateescape")
    except (AttributeError, OSError, ValueError):  # no stdin, or not a plain one
        pass

    if log:
        logger = cast(KTLogger, logging.getLogger("kohakuterrarium.startup"))
        logger.info(
            "stdio encoding configured",
            stdout_encoding=getattr(sys.stdout, "encoding", None),
            stderr_encoding=getattr(sys.stderr, "encoding", None),
            preferred_encoding=locale.getpreferredencoding(False),
        )


class _DropsWithoutRoom(io.FileIO):
    """A file that loses what its full disk does not take, instead of an error."""

    def write(self, data: Any) -> int:
        try:
            return super().write(data)
        except OSError as exc:
            if not tells_full(exc):
                raise
            return len(data)


def print_without_room() -> None:
    """Let this process go on when its output goes to a file whose disk is full.

    It is for a server, whose output is a log.
    """
    for name in ("stdout", "stderr"):
        try:
            handle = getattr(sys, name).fileno()
            if not stat.S_ISREG(os.fstat(handle).st_mode):
                continue
        except (AttributeError, OSError, ValueError):  # none, or not a real one
            continue
        with suppress(OSError):
            getattr(sys, name).flush()
        file = io.BufferedWriter(_DropsWithoutRoom(handle, "w", closefd=False))
        text = io.TextIOWrapper(
            file, encoding="utf-8", errors="replace", line_buffering=True
        )
        setattr(sys, name, text)


# The names that ``log_file_name`` gives.
LOG_NAME = re.compile(
    r"\d{4}-\d{2}-\d{2}_\d{6}_pid(?P<pid>\d+)_[0-9a-f]{8}\.log", re.ASCII
)


def log_file_name(pid: int | None = None) -> str:
    """Build a unique log filename: YYYY-MM-DD_HHMMSS_pid<N>_<pwdhash>.log.

    Ensures each process has its own log file, preventing conflicts
    when multiple kt instances run concurrently. ``pid`` is this process, or one it
    has started and tells the name to.
    """
    now = datetime.datetime.now()
    date_str = now.strftime("%Y-%m-%d_%H%M%S")
    pid = pid or os.getpid()
    try:
        cwd = str(Path.cwd())
    except OSError:  # the folder was deleted
        cwd = ""
    # Short hash of working directory to help identify which session
    cwd_hash = hashlib.md5(cwd.encode()).hexdigest()[:8]
    return f"{date_str}_pid{pid}_{cwd_hash}.log"


_file_logging_off_noted = False


def _note_file_logging_off(error: OSError) -> None:
    """Say once on stderr that this process keeps no log file."""
    global _file_logging_off_noted
    if _file_logging_off_noted:
        return
    _file_logging_off_noted = True
    sys.stderr.write(
        f"kohakuterrarium: no log file ({error}); "
        "set KT_LOG_STDERR=1 to log to stderr\n"
    )


def is_open_at(file: IO[str], path: str | Path) -> bool:
    """Whether ``file`` is still what lies at ``path``; Windows never lets it go."""
    if sys.platform == "win32":
        return True
    try:
        return os.path.samestat(os.fstat(file.fileno()), os.stat(path))
    except OSError:
        return False


# So long a process goes without a log file before it tries to make it again.
REFUSED_SECONDS = 10.0


class _ProcessLogFile(logging.FileHandler):
    """The log file of this process, made when its first line is written.

    Until then it follows the config directory. One that was deleted or moved away is
    made again with the next line. While the file cannot be made (a read-only config
    directory, a drive that is away) the process runs without one and tries again every
    ``REFUSED_SECONDS``. Who logs does not wait for the disk: another thread writes the
    lines, all of them before the process ends.
    """

    def __init__(self, name: str | None = None) -> None:
        path = log_dir() / (name or log_file_name())
        super().__init__(path, encoding="utf-8", delay=True)
        # The folder that took no file, and when it is tried again.
        self._refused_in: Path | None = None
        self._again_at = 0.0
        self._begin()

    def _begin(self) -> None:
        """Set up what a process forked from this one cannot go on with."""
        self._pid = os.getpid()
        # Held while the file is written, opened or closed.
        self._file_lock = threading.RLock()
        self._lines = LineWriter(self._write_lines)

    def _here(self) -> None:
        if self._pid != os.getpid():
            self._begin()

    def path(self) -> Path | None:
        """The file, whether it is there already or not; ``None`` while it is refused.

        Every line logged before is in it.
        """
        self._here()
        self.flush()
        with self._file_lock:
            if self._is_refused():
                return None
            self._leave_lost()
            if self.stream is None:
                self._follow()
            return Path(self.baseFilename)

    def is_current(self) -> bool:
        """Whether lines go to a file of this process in the current config directory."""
        path = self.path()
        return path is not None and self._fits(path)

    def emit(self, record: logging.LogRecord) -> None:
        self._here()
        if self.stream is None:
            if self._is_refused():
                if time.monotonic() < self._again_at:
                    return
            elif not self._start():
                return
        try:
            line = self.format(record) + self.terminator
        except Exception:
            self.handleError(record)
            return
        self._lines.put(line)

    def _write_lines(self, text: str) -> None:
        with self._file_lock:
            self._leave_lost()
            if self.stream is None and not self._start():
                return
            try:
                self.stream.write(text)
                self.stream.flush()
            except OSError as exc:
                _note_file_logging_off(exc)
                self._let_go()
            except Exception:
                self.handleError(logging.makeLogRecord({"msg": text}))

    def flush(self) -> None:
        """Wait until every line logged so far is in the file."""
        self._lines.flush()

    def close(self) -> None:
        with self.lock or nullcontext():
            self._lines.end()
            with self._file_lock:
                super().close()

    def _leave_lost(self) -> None:
        """Close the file when it is no longer at its path."""
        if self.stream and not is_open_at(self.stream, self.baseFilename):
            self._let_go()

    def _let_go(self) -> None:
        """Close the file, what it did not take included; the next line opens it again."""
        stream, self.stream = self.stream, None
        with suppress(OSError):
            stream.close()

    def _start(self) -> bool:
        """Make the file; say once on stderr when that is refused."""
        with self._file_lock:
            if self.stream is not None:
                return True
            if self._is_refused() and time.monotonic() < self._again_at:
                return False
            self._follow()
            try:
                os.makedirs(os.path.dirname(self.baseFilename), exist_ok=True)
                self.stream = self._open()
            except OSError as exc:
                self._refused_in = None if tells_full(exc) else log_dir()
                self._again_at = time.monotonic() + REFUSED_SECONDS
                _note_file_logging_off(exc)
                return False
            self._refused_in = None
            return True

    def _is_refused(self) -> bool:
        """Whether the config directory of now took no file when last tried."""
        return self._refused_in is not None and self._refused_in == log_dir()

    def _follow(self) -> None:
        if not self._fits(Path(self.baseFilename)):
            self.baseFilename = os.path.abspath(log_dir() / log_file_name())

    @staticmethod
    def _fits(path: Path) -> bool:
        folder = Path(os.path.abspath(log_dir()))
        return f"pid{os.getpid()}_" in path.name and path.parent == folder


def enable_file_logging(name: str | None = None) -> None:
    """Ensure this process logs to its per-PID file in the active config dir.

    ``name`` is the one that who started this process has chosen for the file.

    This also repairs a handler inherited from an earlier process or created
    before ``KT_CONFIG_DIR`` was finalized.
    """
    global _handler

    if isinstance(_handler, _ProcessLogFile) and _handler.is_current():
        if name is None or Path(_handler.baseFilename).name == name:
            return

    root_logger = logging.getLogger("kohakuterrarium")
    if _handler is not None:
        root_logger.removeHandler(_handler)
        _handler.close()

    _handler = _ProcessLogFile(name)
    _handler.setFormatter(ColoredFormatter(use_color=False))
    _handler.setLevel(logging.DEBUG)
    _handler.addFilter(_TokenMaskingFilter())
    root_logger.addHandler(_handler)


def log_nowhere() -> None:
    """Keep no log in this process, whose computer is not that of KT."""
    global _handler
    _handler = logging.NullHandler()
    root_logger = logging.getLogger("kohakuterrarium")
    root_logger.handlers[:] = [_handler]
    root_logger.propagate = False


def current_log_path() -> Path | None:
    """The file this process logs to, made at its first line; ``None`` when it keeps none."""
    return _handler.path() if isinstance(_handler, _ProcessLogFile) else None


def get_logger(name: str, level: int | str = logging.INFO) -> KTLogger:
    """
    Get a configured logger for a module.

    By default, logs go to this process's file in ``<config dir>/logs``.
    Set ``KT_LOG_STDERR=1`` to also log to stderr.

    Args:
        name: Module name (typically __name__)
        level: Logging level (default: INFO)

    Returns:
        Configured KTLogger instance
    """
    global _handler

    logger = logging.getLogger(name)

    if isinstance(level, str):
        level = getattr(logging, level.upper(), logging.DEBUG)

    logger.setLevel(level)

    # Only add handler once (to root logger)
    if _handler is None:
        root_logger = logging.getLogger("kohakuterrarium")

        # Default: file handler only
        enable_file_logging()

        # Optional: stderr handler if KT_LOG_STDERR=1
        if LOG_STDERR.read(False):
            enable_stderr_logging()

        root_logger.setLevel(logging.INFO)
        root_logger.propagate = False

    _forward_package(name)
    return cast(KTLogger, logger)


class _ToKohakuTerrarium(logging.Handler):
    """Hands a package's records to the ``kohakuterrarium`` logger's handlers (the log file,
    and stderr or a UI when attached), whichever are current."""

    def emit(self, record: logging.LogRecord) -> None:
        # marked, so a root handler that also sees it (it propagates) can tell
        record.kt_forwarded = True
        target = logging.getLogger("kohakuterrarium")
        if record.levelno >= target.getEffectiveLevel():
            target.handle(record)


_forwarded: set[str] = set()


def _forward_package(name: str) -> None:
    """Loggers made through :func:`get_logger` outside ``kohakuterrarium`` (packages such
    as ``kt_biome``) log where KT does; without this, Python's last-resort handler prints
    their warnings to stderr, over a terminal UI."""
    top = name.split(".", 1)[0]
    if top == "kohakuterrarium" or top in _forwarded:
        return
    _forwarded.add(top)
    # records still propagate (an app's or pytest's root handlers see them too); having a
    # handler on the way is what keeps the last-resort one quiet
    logging.getLogger(top).addHandler(_ToKohakuTerrarium())


def set_level(level: int | str) -> None:
    """
    Set global logging level for all kohakuterrarium loggers.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, or int)
    """
    if isinstance(level, str):
        level = getattr(logging, level.upper(), logging.DEBUG)

    root_logger = logging.getLogger("kohakuterrarium")
    root_logger.setLevel(level)
    if _handler:
        _handler.setLevel(level)
    if _stderr_handler:
        _stderr_handler.setLevel(level)


def get_level_name() -> str:
    """The name of the level of all kohakuterrarium loggers."""
    return logging.getLevelName(logging.getLogger("kohakuterrarium").level)


class TUILogHandler(logging.Handler):
    """
    Log handler that routes records to a TUI session's Logs tab.

    Replaces the stderr handler when TUI mode is active so logs
    don't interfere with the full-screen display.
    """

    def __init__(self, write_func: Any, level: int = logging.DEBUG):
        super().__init__(level)
        self._write_func = write_func
        self.setFormatter(ColoredFormatter(use_color=False))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            self._write_func(msg)
        except Exception as e:
            _ = e  # intentionally suppressed: logging errors must not crash the app


_tui_handler: logging.Handler | None = None
_stderr_handler: logging.Handler | None = None


def enable_stderr_logging(level: int | str = logging.DEBUG) -> None:
    """Attach a stderr handler on top of the existing file handler.

    Idempotent: a second call updates the level of the existing handler
    instead of adding a duplicate. Safe to call after ``get_logger`` has
    initialized the root handler.

    Args:
        level: Minimum level the stderr handler will emit at.
    """
    global _stderr_handler

    if isinstance(level, str):
        level = getattr(logging, level.upper(), logging.DEBUG)

    root_logger = logging.getLogger("kohakuterrarium")
    if _stderr_handler is not None:
        _stderr_handler.setLevel(level)
        return

    _stderr_handler = FlushingStreamHandler(sys.stderr)
    _stderr_handler.setFormatter(ColoredFormatter(use_color=True))
    _stderr_handler.setLevel(level)
    _stderr_handler.addFilter(_TokenMaskingFilter())
    root_logger.addHandler(_stderr_handler)


def disable_stderr_logging() -> None:
    """Remove the stderr handler if one was attached."""
    global _stderr_handler
    if _stderr_handler is None:
        return
    root_logger = logging.getLogger("kohakuterrarium")
    root_logger.removeHandler(_stderr_handler)
    _stderr_handler = None


def enable_tui_logging(write_func: Any) -> None:
    """Add a TUI handler that routes logs to a TUI write function.

    The file handler keeps running — TUI handler is additive.
    """
    global _tui_handler
    root_logger = logging.getLogger("kohakuterrarium")
    _tui_handler = TUILogHandler(write_func)
    root_logger.addHandler(_tui_handler)


def disable_tui_logging() -> None:
    """Remove the TUI log handler."""
    global _tui_handler
    if _tui_handler:
        root_logger = logging.getLogger("kohakuterrarium")
        root_logger.removeHandler(_tui_handler)
        _tui_handler = None
