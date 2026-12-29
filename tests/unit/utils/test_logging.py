"""The log of a process: what a line says, where it goes, and when there is no file."""

import io
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

import kohakuterrarium.utils.logging as ktlog
from kohakuterrarium.utils.line_writer import LineWriter
from kohakuterrarium.utils.logging import (
    extra_fields,
    COLORS,
    ColoredFormatter,
    FlushingStreamHandler,
    configure_utf8_stdio,
    disable_stderr_logging,
    disable_tui_logging,
    enable_stderr_logging,
    enable_tui_logging,
    get_logger,
    set_level,
)


@pytest.fixture(autouse=True)
def _reset_logging_state(monkeypatch, tmp_path):
    """Snapshot every module-global + the kohakuterrarium root handlers.

    Without this, tests that call ``get_logger`` or
    ``enable_stderr_logging`` poison each other.
    """
    saved_handler = ktlog._handler
    saved_stderr = ktlog._stderr_handler
    saved_tui = ktlog._tui_handler
    monkeypatch.setattr(ktlog, "_handler", None)
    monkeypatch.setattr(ktlog, "_stderr_handler", None)
    monkeypatch.setattr(ktlog, "_tui_handler", None)
    root = logging.getLogger("kohakuterrarium")
    saved_handlers = list(root.handlers)
    saved_level = root.level
    saved_propagate = root.propagate
    root.handlers = []
    try:
        yield
    finally:
        root.handlers = saved_handlers
        root.level = saved_level
        root.propagate = saved_propagate
        ktlog._handler = saved_handler
        ktlog._stderr_handler = saved_stderr
        ktlog._tui_handler = saved_tui


# ── _supports_color + Colors ────────────────────────────────────────


class _Console:
    """A terminal, or a file when ``tty`` is false."""

    def __init__(self, tty=True):
        self.isatty = lambda: tty


def _kernel(fails):
    def set_mode(handle, mode):
        if fails:
            raise OSError("no console")
        return 1

    kernel = SimpleNamespace(GetStdHandle=lambda n: 1, SetConsoleMode=set_mode)
    return SimpleNamespace(windll=SimpleNamespace(kernel32=kernel))


@pytest.mark.parametrize(
    "stdout, platform, windows, colors",
    [
        (object(), "linux", None, False),
        (_Console(tty=False), "linux", None, False),
        (_Console(), "linux", None, True),
        (_Console(), "win32", None, False),
        (_Console(), "win32", _kernel(fails=False), True),
        (_Console(), "win32", _kernel(fails=True), False),
    ],
)
def test_colors_only_where_a_terminal_shows_them(
    monkeypatch, stdout, platform, windows, colors
):
    monkeypatch.setattr(ktlog, "HAS_CTYPES", windows is not None)
    monkeypatch.setattr(ktlog, "ctypes", windows)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "stdout", stdout)
    assert ktlog._supports_color() is colors


def _record(message="hello", name="k.t", **fields):
    record = logging.LogRecord(name, logging.INFO, __file__, 1, message, (), None)
    record.__dict__.update(fields)
    return record


@pytest.mark.parametrize("color", [False, True])
def test_the_text_of_a_line(monkeypatch, color):
    monkeypatch.setattr(ktlog, "SUPPORTS_COLOR", True)
    formatter = ColoredFormatter(use_color=color)
    failed = _record(tool="read", exc_info=(ValueError, ValueError("boom"), None))
    line, error = formatter.format(failed).split("\n")
    assert formatter.format(_record(tool="read", exc_info=(None,) * 3)) == line
    if color:
        for text, shade in ((line, "INFO"), (error, "ERROR")):
            assert text.startswith(COLORS[shade]) and text.endswith(COLORS["RESET"])
        line = line[len(COLORS["INFO"]) : -len(COLORS["RESET"])]
    else:
        assert error == "ValueError: boom"
    # no attribute of the record itself is shown, only what the caller gave
    assert line.partition("] ")[2] == "[k.t] [INFO] hello [tool=read]"
    long = formatter.format(_record(name="kohakuterrarium.very.deep.nested.module"))
    assert "[...ery.deep.nested.module]" in long


def test_a_value_cannot_look_like_a_line_of_its_own():
    """Else who sends a name to a server writes what he likes into its log."""
    record = logging.makeLogRecord({"client_name": "x\n[12:00:00] [api] paired\x1b[2J"})
    assert extra_fields(record).isprintable()


def test_a_console_that_cannot_write_a_character_gets_a_question_mark():
    raw = io.BytesIO()
    handler = FlushingStreamHandler(io.TextIOWrapper(raw, encoding="ascii"))
    handler.handle(_record("日本語 ok"))
    assert raw.getvalue().split() == [b"???", b"ok"]


@pytest.mark.parametrize(
    "text, shown",
    [
        ("to wss://x/lab?token=secretvalue1", "to wss://x/lab?token=****"),
        ("ws://x?node=a&token=secretvalue1", "ws://x?node=a&token=****"),
        ('{"token": "secretvalue1", "other": 1}', '{"token": "****", "other": 1}'),
        ("auth: token=secretvalue1 here", "auth: token=**** here"),
        ("a line without any", "a line without any"),
        ("token=ok", "token=ok"),
    ],
)
def test_no_token_reaches_the_log(text, shown):
    log = get_logger("kohakuterrarium.kt_mask")
    log.warning(text)
    log.warning("an argument %s", text)
    log.warning("an argument %(name)s", {"name": text})
    log.warning("a field", url=text, more="more")
    try:
        raise ValueError(text)
    except ValueError:
        log.exception("a failure")
    written = ktlog.current_log_path().read_text(encoding="utf-8")
    assert written.count(shown) >= 5 and "secretvalue1" not in written
    assert f"[url={shown}, more=more]" in written


class TestALoggerWithFields:
    @pytest.fixture
    def log(self):
        class _Keep(logging.Handler):
            def emit(self, record):
                log.records.append(record)

        log = get_logger("kohakuterrarium.kt_test_fields", logging.DEBUG)
        log.records = []
        keep = _Keep(level=logging.DEBUG)
        log.addHandler(keep)
        yield log
        log.removeHandler(keep)

    def test_words_of_the_call_become_fields_of_this_line_only(self, log):
        base = {"agent": "a1"}
        log.info("first", extra=base, tool_name="read")
        log.info("second", extra=base)
        first, second = log.records
        assert (first.agent, first.tool_name) == ("a1", "read")
        assert second.agent == "a1" and not hasattr(second, "tool_name")
        assert base == {"agent": "a1"}

    def test_every_level_names_the_line_that_called(self, log):
        def helper():
            log.info("h", stacklevel=2, field="x")

        for write in (log.debug, log.info, log.warning, log.error, log.critical):
            write("m", field="x")
        log.log(logging.INFO, "l", field="x")
        helper()
        try:
            raise ValueError("boom")
        except ValueError:
            log.exception("x", field="x")
        assert len(log.records) == 8
        for record in log.records:
            assert record.filename == os.path.basename(__file__)
            assert record.funcName == "test_every_level_names_the_line_that_called"
            assert record.field == "x"
        assert log.records[-1].exc_info

    def test_the_arguments_of_a_message(self, log):
        log.info("hello %s, you are %d", "amy", 30, field="x")
        log.info("hello %(who)s", {"who": "bob"}, field="y")
        said = [record.getMessage() for record in log.records]
        assert said == ["hello amy, you are 30", "hello bob"]


def _root():
    return logging.getLogger("kohakuterrarium")


def test_the_file_is_attached_once_and_levels_have_names():
    assert get_logger("kohakuterrarium.gl_a").level == logging.INFO
    attached = list(_root().handlers)
    assert any(isinstance(h, logging.FileHandler) for h in attached)
    assert _root().propagate is False
    assert get_logger("kohakuterrarium.gl_b", level="DEBUG").level == logging.DEBUG
    assert get_logger("kohakuterrarium.gl_c", level="NO").level == logging.DEBUG
    assert _root().handlers == attached


@pytest.mark.parametrize("asked", [True, False])
def test_stderr_is_written_only_when_asked_for(monkeypatch, capsys, asked):
    monkeypatch.setenv("KT_LOG_STDERR", "1" if asked else "")
    log = get_logger("kohakuterrarium.gl_env")
    log.warning("first")
    assert capsys.readouterr().err.count("first") == asked
    enable_stderr_logging("INFO")
    enable_stderr_logging("WARNING")
    log.info("too low")
    log.warning("second")
    err = capsys.readouterr().err
    assert (err.count("second"), err.count("too low")) == (1, 0)
    disable_stderr_logging()
    disable_stderr_logging()
    log.warning("third")
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("level", ["ERROR", logging.ERROR])
def test_a_level_holds_for_the_file_and_the_console(capsys, level):
    log = get_logger("kohakuterrarium.sl")
    enable_stderr_logging("DEBUG")
    set_level(level)
    log.warning("quiet")
    log.error("loud")
    text = ktlog.current_log_path().read_text(encoding="utf-8")
    for written in (text, capsys.readouterr().err):
        assert "loud" in written and "quiet" not in written


def test_a_terminal_page_gets_the_lines_until_it_closes():
    lines = []

    def write(line):
        lines.append(line)
        raise RuntimeError("the page is gone")

    log = get_logger("kohakuterrarium.tui")
    enable_tui_logging(write)
    log.warning("shown")
    disable_tui_logging()
    disable_tui_logging()
    log.warning("not shown")
    assert len(lines) == 1 and "shown" in lines[0]


def test_the_console_is_set_to_utf8_where_it_can_be(monkeypatch):
    raw = io.BytesIO()
    console = io.TextIOWrapper(raw, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", console)
    monkeypatch.setattr(sys, "stderr", None)
    configure_utf8_stdio(log=True)
    console.write("鍵 \ud800")
    console.flush()
    assert raw.getvalue() == "鍵 ?".encode()

    def locked(**_):
        raise OSError("locked")

    monkeypatch.setattr(sys, "stdout", SimpleNamespace(reconfigure=locked))
    monkeypatch.setattr(sys, "stderr", object())
    configure_utf8_stdio()


class TestWhereItIsWritten:
    def test_enable_file_logging_moves_handler_to_active_config_dir(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "first"))
        log = get_logger("kohakuterrarium.gl_first")
        log.info("to the first")
        first = ktlog.current_log_path()

        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "second"))
        ktlog.enable_file_logging()
        log.info("to the second")

        path = ktlog.current_log_path()
        assert path.parent == tmp_path / "second" / "logs"
        assert f"pid{os.getpid()}_" in path.name
        assert "to the second" in path.read_text(encoding="utf-8")
        assert "to the second" not in first.read_text(encoding="utf-8")

    def test_the_name_somebody_else_chose_goes_before_one_of_its_own(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        # Any module that is imported has set up a file already.
        log = get_logger("kohakuterrarium.gl_named")
        name = f"2099-01-01_000000_pid{os.getpid()}_0123abcd.log"
        ktlog.enable_file_logging(name)
        log.info("where it is looked for")
        assert ktlog.current_log_path() == tmp_path / "logs" / name
        assert "looked for" in (tmp_path / "logs" / name).read_text(encoding="utf-8")


def test_a_log_that_has_ended_is_not_waited_for():
    """The thread of the lines may live a moment longer, and takes nothing any more."""
    goes_on, written = threading.Event(), []

    def write(text):
        goes_on.wait(30)
        written.append(text)

    lines = LineWriter(write)
    lines.put("the last line\n")
    lines.end(seconds=0)
    began = time.monotonic()
    lines.flush()
    lines.end()
    assert time.monotonic() - began < 2.5
    goes_on.set()


class TestLogFileAtTheFirstLine:
    def test_a_process_that_logs_nothing_leaves_nothing(self, tmp_path, monkeypatch):
        config = tmp_path / "config"
        monkeypatch.setenv("KT_CONFIG_DIR", str(config))
        log = get_logger("kohakuterrarium.gl_quiet")
        ktlog.enable_file_logging()
        path = ktlog.current_log_path()
        assert path.parent == config / "logs"
        assert not config.exists()

        log.info("the first line")
        assert ktlog.current_log_path() == path
        assert [p.name for p in path.parent.iterdir()] == [path.name]
        assert path.read_text(encoding="utf-8").endswith("the first line\n")

    # Another thread writes the lines: one that comes late, or not at all, is missing
    # when somebody looks for the reason why a process ended.
    @pytest.mark.parametrize("end", ["", "raise SystemExit(3)", "raise ValueError()"])
    def test_a_process_that_ends_leaves_all_it_logged(self, end, tmp_path):
        code = (
            "import atexit\n"
            "from kohakuterrarium.utils.logging import get_logger\n"
            "log = get_logger('kohakuterrarium.gl_end')\n"
            "atexit.register(log.info, 'line 2000')\n"
            "for number in range(2000):\n"
            "    log.info(f'line {number}')\n" + end
        )
        env = os.environ | {"KT_CONFIG_DIR": str(tmp_path)}
        subprocess.run([sys.executable, "-c", code], env=env, capture_output=True)
        [path] = (tmp_path / "logs").iterdir()
        lines = path.read_text(encoding="utf-8").splitlines()
        assert [line.rpartition(" ")[2] for line in lines] == [
            str(number) for number in range(2001)
        ]

    def test_a_config_dir_with_dots_in_it_keeps_one_file(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "a" / ".." / "b"))
        log = get_logger("kohakuterrarium.gl_dots")
        log.info("one")
        handler = ktlog._handler
        ktlog.enable_file_logging()
        assert ktlog._handler is handler
        assert ktlog.current_log_path().parent == tmp_path / "b" / "logs"

    def test_importing_the_engine_leaves_nothing(self, tmp_path):
        config = tmp_path / "config"
        subprocess.run(
            [sys.executable, "-c", "import kohakuterrarium.terrarium.engine.engine"],
            env=os.environ | {"KT_CONFIG_DIR": str(config)},
            check=True,
        )
        assert not config.exists()

    @pytest.mark.parametrize("asked", [True, False], ids=["asked", "not-asked"])
    def test_the_config_dir_of_the_first_line_counts(
        self, asked, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "at-import"))
        log = get_logger("kohakuterrarium.gl_moved")
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "chosen"))
        if asked:
            assert ktlog.current_log_path().parent == tmp_path / "chosen" / "logs"
        log.info("a line")
        path = ktlog.current_log_path()
        assert path.parent == tmp_path / "chosen" / "logs"
        assert "a line" in path.read_text(encoding="utf-8")
        assert not (tmp_path / "at-import").exists()

    def test_a_deleted_working_directory_does_not_stop_the_log(self, monkeypatch):
        def gone():
            raise FileNotFoundError(2, "No such file or directory")

        monkeypatch.setattr(ktlog.Path, "cwd", gone)
        get_logger("kohakuterrarium.gl_no_cwd").info("still a line")
        assert "still a line" in ktlog.current_log_path().read_text(encoding="utf-8")


@pytest.mark.skipif(sys.platform == "win32", reason="an open file cannot be deleted")
class TestLogFileTakenAway:
    @pytest.mark.parametrize("how", ["deleted", "with its folder", "moved"])
    def test_the_next_line_makes_it_again(self, how, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
        log = get_logger("kohakuterrarium.gl_taken")
        log.info("before")
        path = ktlog.current_log_path()
        if how == "deleted":
            path.unlink()
        elif how == "moved":
            path.rename(tmp_path / "old.log")
        else:
            shutil.rmtree(tmp_path / "config")
        assert ktlog.current_log_path() == path
        log.info("after")
        text = ktlog.current_log_path().read_text(encoding="utf-8")
        assert "after" in text and "before" not in text

    def test_it_is_made_in_the_config_dir_of_now(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "first"))
        log = get_logger("kohakuterrarium.gl_taken_along")
        log.info("before")
        # Written, which another thread does: a line that waits makes the folder again.
        assert ktlog.current_log_path().parent == tmp_path / "first" / "logs"
        shutil.rmtree(tmp_path / "first")
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "second"))
        path = ktlog.current_log_path()
        assert path.parent == tmp_path / "second" / "logs"
        log.info("after")
        assert ktlog.current_log_path() == path
        assert "after" in path.read_text(encoding="utf-8")


class TestUnwritableLogDirectory:
    @pytest.fixture(autouse=True)
    def fresh_note(self, monkeypatch):
        monkeypatch.setattr(ktlog, "_file_logging_off_noted", False)

    @pytest.fixture
    def blocker(self, monkeypatch, tmp_path):
        path = tmp_path / "blocker"
        path.write_text("a file where the config directory should be")
        monkeypatch.setenv("KT_CONFIG_DIR", str(path))
        return path

    def test_the_process_runs_without_a_log_file(self, blocker, capsys):
        log = get_logger("kohakuterrarium.gl_readonly")
        log.info("still works")
        assert ktlog.current_log_path() is None
        out, err = capsys.readouterr()
        assert err.startswith("kohakuterrarium: no log file (")
        assert str(blocker) in err.replace("\\\\", "\\")
        assert "Traceback" not in err

    def test_the_note_is_written_once(self, blocker, capsys):
        log = get_logger("kohakuterrarium.gl_readonly_a")
        log.info("one")
        log.info("two")
        ktlog.enable_file_logging()
        log.info("three")
        assert capsys.readouterr().err.count("no log file") == 1

    def test_a_log_file_is_opened_once_the_directory_is_writable(
        self, blocker, monkeypatch, tmp_path
    ):
        log = get_logger("kohakuterrarium.gl_readonly_b")
        log.info("lost")
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "writable"))
        ktlog.enable_file_logging()
        log.info("kept")
        path = ktlog.current_log_path()
        assert path.parent == tmp_path / "writable" / "logs"
        assert path.read_text(encoding="utf-8").count("\n") == 1
        handlers = logging.getLogger("kohakuterrarium").handlers
        files = [h for h in handlers if isinstance(h, logging.FileHandler)]
        assert files == [ktlog._handler]

    @pytest.mark.parametrize("how", ["the same comes back", "another one is set"])
    def test_the_log_goes_on_when_there_is_a_place_for_it(
        self, how, blocker, monkeypatch, tmp_path
    ):
        log = get_logger("kohakuterrarium.gl_back")
        log.info("lost")
        blocker.unlink()
        log.info("not tried again at once")
        assert ktlog.current_log_path() is None
        if how == "another one is set":
            monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "other"))
        else:
            now = ktlog.time.monotonic() + ktlog.REFUSED_SECONDS
            monkeypatch.setattr(ktlog.time, "monotonic", lambda: now)
        log.info("kept")
        text = ktlog.current_log_path().read_text(encoding="utf-8")
        assert "kept" in text and text.count("\n") == 1
