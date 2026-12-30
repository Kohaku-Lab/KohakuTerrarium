"""Shared fixtures for the entire test suite.

Discipline rules — every test in any tier must follow these:

1. **Behavior asserts, not shape asserts.**  ``assert resp.status_code in
   {200, 400}`` is forbidden — assert the EXACT expected status and a
   specific observable side effect (state change, event fired, return
   value content).
2. **No silent mock-passthroughs.**  If a fake is used, its job is to
   stand in for a deterministic dependency (filesystem, network, LLM
   response), not to replace the unit under test.
3. **No global state leaks.**  Tests that touch a global registry
   (``lifecycle._meta``, ``api.deps._service``, …) MUST snapshot +
   restore that state.  Use the ``isolate_global_state`` fixture.

These rules are how we earn the right to claim "covered."
"""

import asyncio
import atexit
import ipaddress
import logging
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

try:
    import kohakutui  # noqa: F401  (ktui's renderer, in the ``ktui`` extra)
except ImportError:
    # without the extra the ktui suites cannot import, so they are not collected
    collect_ignore = ["integration/terminal/test_ktui.py", "unit/terminal/ktui"]

# Ensure ``src/`` is on the import path even outside the editable
# install — some CI configurations don't run ``pip install -e .`` first.
_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

# What KT writes before a fixture runs (its modules are imported and may log
# while pytest collects) goes to this folder; each test then gets its own.
_SESSION_CONFIG_DIR = Path(tempfile.mkdtemp(prefix="kt-test-session-config-"))
os.environ["KT_CONFIG_DIR"] = str(_SESSION_CONFIG_DIR)
# Each names data of whoever runs the tests that lies outside of that folder.
for _name in ("KT_SESSION_DIR", "KT_AUTH_DB", "KT_CONFIG_FILE"):
    os.environ.pop(_name, None)
# The operator's home, captured before any fixture redirects HOME; read-only.
os.environ.setdefault("KT_TEST_REAL_HOME", str(Path.home()))
# Tests look at colours; a test without them sets it itself.
os.environ.pop("NO_COLOR", None)
# Paths that modules compute from the home folder while they are imported.
_SESSION_HOME = Path(tempfile.mkdtemp(prefix="kt-test-session-home-"))
for _name in ("HOME", "USERPROFILE"):
    os.environ[_name] = str(_SESSION_HOME)


def _remove_session_folders() -> None:
    logging.shutdown()  # Windows deletes no open log file.
    for folder in (_SESSION_CONFIG_DIR, _SESSION_HOME):
        shutil.rmtree(folder, ignore_errors=True)


atexit.register(_remove_session_folders)

# Colours are compared exactly, so the emulated terminal has all of them everywhere.
os.environ["COLORTERM"] = "truecolor"
# Commands answer in the language of the computer, which must not decide a test.
os.environ["LC_ALL"] = "en_US.UTF-8"
# LiteLLM reads its bundled cost map instead of retrying a blocked download.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

from tests.helpers import real_config_guard  # noqa: E402

_popen_init = subprocess.Popen.__init__
# A test may say that it runs on another system.
_ON_WINDOWS = sys.platform == "win32"


def _popen_init_apart(self, *args, **kwargs):
    """Start a child that cannot find the operator's folders and opens no window."""
    kwargs["env"] = real_config_guard.child_environment(
        kwargs.get("env"), _SESSION_CONFIG_DIR
    )
    if _ON_WINDOWS:
        # A detached parent has no console, so every console child (xdist workers,
        # import-contract probes, git) would open its own window.
        flags = kwargs.get("creationflags", 0)
        if not flags & (subprocess.CREATE_NEW_CONSOLE | subprocess.DETACHED_PROCESS):
            kwargs["creationflags"] = flags | subprocess.CREATE_NO_WINDOW
    _popen_init(self, *args, **kwargs)


subprocess.Popen.__init__ = _popen_init_apart

from kohakuterrarium.llm.discovery.endpoints import CATALOG_KEY_ENVS  # noqa: E402
from kohakuterrarium.llm.profiles.api_keys import PROVIDER_KEY_MAP  # noqa: E402
from kohakuterrarium.testing.llm_seam import (  # noqa: E402
    forbid_real_providers,
    install_llm_seam,
)
from kohakuterrarium.hosting.at_login import entries as login_entries  # noqa: E402
from kohakuterrarium.launcher import listing  # noqa: E402
from kohakuterrarium.utils.platform import user_path  # noqa: E402
from kohakuterrarium.utils.logging import disable_stderr_logging
from kohakuterrarium.utils.process.fd_limit import raise_fd_limit  # noqa: E402
from kohakuterrarium.utils.process.job import join_own_job  # noqa: E402
from tests.helpers.sessions import resume_shadow
from tests.helpers.system import (
    checkout,
    log_fields,
    standstill,
    whole_teardown,
    windows_runs,
)
from tests.helpers.network.closed_ports import ask_once  # noqa: E402
from tests.helpers.browser.site import enforce_browser  # noqa: E402
from tests.helpers.system.fake_winreg import FakeWinreg  # noqa: E402

if sys.platform == "win32":
    # A test that is killed or over its time limit runs no cleanup; the servers it
    # started end with this process all the same.
    join_own_job()

_LOOPBACK_NAMES = {"localhost", "localhost.localdomain", "ip6-localhost", ""}
_NETWORK_GUARD = {"blocked": False}
# The HTTP and the lab port of a KT server started without options.
_KT_DEFAULT_PORTS = (8001, 8100)


def _is_loopback(host) -> bool:
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "ignore")
    host = str(host).strip("[]").split("%", 1)[0].lower()
    if host in _LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback or host in ("0.0.0.0", "::")
    except ValueError:
        return False


def _network_audit(event, args):
    """Refuse non-loopback connects and lookups, and the operator's own server,
    while a test blocks the network."""
    if not _NETWORK_GUARD["blocked"]:
        return
    if event in ("socket.connect", "socket.bind"):
        address = args[1]
        if not isinstance(address, tuple) or len(address) < 2:
            return
        host, port = address[:2]
    elif event == "socket.getaddrinfo":
        host, port = args[0], None
    else:
        return
    if port in _KT_DEFAULT_PORTS and _is_loopback(host):
        raise OSError(
            f"port {port} is refused in tests: the operator's own KT server may "
            "use it; let the test bind port 0"
        )
    if event != "socket.bind" and not _is_loopback(host):
        raise OSError(
            f"network is blocked in tests (to {host!r}); "
            "mark the test @pytest.mark.allow_network if it must reach out"
        )


sys.addaudithook(_network_audit)
sys.addaudithook(real_config_guard.refuse_writes)

if sys.platform == "win32":
    # Windows event loops connect without raising the audit event.
    _proactor_connect = asyncio.IocpProactor.connect

    def _proactor_connect_audited(self, conn, address):
        _network_audit("socket.connect", (conn, address))
        _ask_this_computer_once(conn, address)
        return _proactor_connect(self, conn, address)

    asyncio.IocpProactor.connect = _proactor_connect_audited

    def _ask_this_computer_once(sock, address):
        if isinstance(address, tuple) and _is_loopback(address[0]):
            ask_once(sock)

    def _connect(self, address):
        _ask_this_computer_once(self, address)
        return super(socket.socket, self).connect(address)

    def _connect_ex(self, address):
        _ask_this_computer_once(self, address)
        return super(socket.socket, self).connect_ex(address)

    socket.socket.connect = _connect
    socket.socket.connect_ex = _connect_ex

_REAL_CONFIG_SNAPSHOT: dict[str, real_config_guard.Stamp] | None = None


@pytest.hookimpl(tryfirst=True)
def pytest_sessionstart(session):
    """Capture the real-config baseline once in the pytest controller."""
    global _REAL_CONFIG_SNAPSHOT
    log_fields.install(session.config)
    if hasattr(session.config, "workerinput"):
        return
    _REAL_CONFIG_SNAPSHOT = real_config_guard.snapshot()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    """Browser tests fail instead of skipping under ``KT_TEST_REQUIRE_BROWSER=1``."""
    report = yield
    enforce_browser(report)
    return report


# The config folder of a test, beside the folder of the test.
_CONFIG_HOME = pytest.StashKey[Path]()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item):
    """Remove the config folder once nothing that the test replaced stands any more."""
    try:
        return (yield)
    finally:
        if home := item.stash.get(_CONFIG_HOME, None):
            shutil.rmtree(home, ignore_errors=True)


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    """Check the real-config net change after the complete test session."""
    if _REAL_CONFIG_SNAPSHOT is None or hasattr(session.config, "workerinput"):
        return
    leaks = real_config_guard.find_leaks(
        _REAL_CONFIG_SNAPSHOT, real_config_guard.snapshot()
    )
    if not leaks:
        return
    daemon = real_config_guard.running_daemon_pid()
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if daemon is not None:
        if reporter is not None:
            reporter.write_line(
                f"real-config pollution guard skipped: daemon pid {daemon} is running; "
                "its writes cannot be distinguished from test writes",
                yellow=True,
            )
        return
    if reporter is not None:
        reporter.write_line(
            "tests wrote to the operator's real ~/.kohakuterrarium/:\n"
            + "\n".join(leaks),
            red=True,
        )
    session.exitstatus = pytest.ExitCode.TESTS_FAILED


LOCAL_TEST_WORKERS = 16
MAX_TEST_WORKERS = 64
_E2E_DIR = _ROOT / "tests" / "e2e"


@pytest.hookimpl(optionalhook=True)
def pytest_xdist_auto_num_workers(config):
    """Worker count for ``-n auto``: ``KT_TEST_WORKERS``, else min(16, cpus), cap 64."""
    raw = os.environ.get("KT_TEST_WORKERS", "").strip()
    count = int(raw) if raw else min(LOCAL_TEST_WORKERS, os.cpu_count() or 1)
    return max(0, min(count, MAX_TEST_WORKERS))


@pytest.fixture
def protection():
    """What replaces things for every test; ``monkeypatch.undo()`` in a test leaves it."""
    patch = pytest.MonkeyPatch()
    yield patch
    patch.undo()


@pytest.fixture(autouse=True)
def isolate_global_state():
    """Snapshot every module-global registry used by the framework.

    Tests routinely mutate ``lifecycle._meta``, ``api.deps._service``,
    ``llm.profiles.api_keys._resolver``, etc.  Without isolation a failure in
    one test poisons the next; we've already had several "passes
    alone, fails in suite" episodes in the old suite.
    """
    snapshots: dict[str, object] = {}

    # NB: studio session bookkeeping (the old ``lifecycle._meta`` /
    # ``_session_stores`` module globals) is now INSTANCE-scoped on the
    # engine/service (``studio.sessions.registry``) — it dies with the
    # per-test engine and needs no snapshot here.

    try:
        from kohakuterrarium.api import deps

        snapshots["deps._service"] = deps._service
        snapshots["deps._node"] = deps._node
    except Exception:
        pass

    try:
        from kohakuterrarium.llm.profiles import api_keys

        snapshots["api_keys._resolver"] = getattr(api_keys, "_resolver", None)
    except Exception:
        pass

    try:
        from kohakuterrarium.llm.codex import auth as codex_auth

        snapshots["codex_auth._resolver"] = getattr(codex_auth, "_resolver", None)
    except Exception:
        pass

    try:
        from kohakuterrarium.llm.profiles import backends
        from kohakuterrarium.llm.presets import store as preset_store

        snapshots["preset_store._remote_presets"] = dict(preset_store._remote_presets)
        snapshots["backends._remote_backends"] = dict(backends._remote_backends)
    except Exception:
        pass

    yield snapshots

    try:
        from kohakuterrarium.api import deps

        deps._service = snapshots.get("deps._service")
        deps._node = snapshots.get("deps._node")
    except Exception:
        pass

    try:
        from kohakuterrarium.llm.profiles import api_keys

        api_keys._resolver = snapshots.get("api_keys._resolver")
    except Exception:
        pass

    try:
        from kohakuterrarium.llm.codex import auth as codex_auth

        codex_auth._resolver = snapshots.get("codex_auth._resolver")
    except Exception:
        pass

    try:
        from kohakuterrarium.llm.profiles import backends
        from kohakuterrarium.llm.presets import store as preset_store

        preset_store._remote_presets.clear()
        preset_store._remote_presets.update(
            snapshots.get("preset_store._remote_presets", {})
        )
        backends._remote_backends.clear()
        backends._remote_backends.update(snapshots.get("backends._remote_backends", {}))
    except Exception:
        pass


# Make Windows-locale issues go away — every test runs UTF-8.
os.environ.setdefault("PYTHONUTF8", "1")


def pytest_configure(config):
    """Use pytest-timeout's ``signal`` method on POSIX so a single
    hanging test FAILS that test and continues with the next one,
    instead of ``os._exit(1)``-ing the whole pytest process (which
    is what the ``thread`` method does — it can't actually interrupt
    a blocking native call from another thread).

    ``signal`` mode relies on ``SIGALRM`` which is POSIX-only; on
    Windows we keep the project default (``thread``) so the test
    suite still runs.  The pyproject default stays at ``thread`` so
    nothing changes for explicit ``--timeout-method`` overrides.
    """
    # macOS allows a program 256 open files; KT lifts that itself where it starts.
    raise_fd_limit()
    windows_runs.install(config)
    whole_teardown.install()
    standstill.install(config)
    checkout.install(config)
    if sys.platform != "win32":
        try:
            config.option.timeout_method = "signal"
        except Exception:
            pass
    config.addinivalue_line(
        "markers",
        "real_llm_provider: build real provider classes (against fakes); "
        "lifts the LLM seam and the real-provider block",
    )
    config.addinivalue_line(
        "markers", "allow_network: lift the non-loopback network block"
    )


@pytest.fixture(autouse=True)
def _environment_as_before():
    """Take back the variables that the code under test gave its own process.

    ``monkeypatch.delenv`` of a name that is not set takes back nothing that is set later.
    """
    before = dict(os.environ)
    yield
    for name in os.environ.keys() - before.keys():
        del os.environ[name]
    for name, value in before.items():
        if os.environ.get(name) != value:
            os.environ[name] = value


@pytest.fixture(autouse=True)
def _logging_as_before():
    """Undo the logging that a test which ran a command left on.

    Its handler holds the error stream of that test, which is closed for the next one;
    its level, and that of the log file, would hide the records of the next one.
    """
    kt = logging.getLogger("kohakuterrarium")
    level = kt.level
    files = {h: h.level for h in kt.handlers if isinstance(h, logging.FileHandler)}
    yield
    disable_stderr_logging()
    kt.setLevel(level)
    for handler in kt.handlers:
        if isinstance(handler, logging.FileHandler):
            handler.setLevel(files.get(handler, logging.DEBUG))


@pytest.fixture(autouse=True)
def _fresh_model_registry():
    """Isolate the models.dev registry cache around every test.

    A cached success or failure from one test must not change what another
    test (unit or integration) sees from ``load_index``. Nor does the default model
    that the host of a worker lent it.
    """
    from kohakuterrarium.llm import model_registry
    from kohakuterrarium.llm.presets.store import set_remote_default

    model_registry.reset()
    yield
    model_registry.reset()
    set_remote_default("")


@pytest.fixture(autouse=True)
def _patient_with_machines(protection):
    """Another machine is waited for as long as a slow computer needs.

    Whoever is late after a second is shown as it was before; a test about that
    shortens the time itself.
    """
    if late := sys.modules.get("kohakuterrarium.terrarium.multi_node.late"):
        protection.setattr(late, "SOON_SECONDS", 20.0)


@pytest.fixture(autouse=True)
def _nothing_asked_for(protection):
    """No test finds what another installed, nor what a program told it of its login."""
    if installs := sys.modules.get("kohakuterrarium.studio.setup.installs"):
        protection.setattr(installs, "_works", {})


@pytest.fixture(autouse=True)
def _default_isolated_config_dir(request, tmp_path, protection):
    """Belt-and-braces: every test gets a tmp ``KT_CONFIG_DIR``.

    Any code path that saves a profile / api key / mcp server / ui pref
    / codex token resolves its path fresh through
    :func:`kohakuterrarium.utils.config_dir.config_dir` — honouring
    ``KT_CONFIG_DIR``.  A test that legitimately needs a specific
    config root sets ``KT_CONFIG_DIR`` itself (and our value here is
    overridden), but a test that *forgets* still writes into tmp
    instead of polluting the operator's real ``~/.kohakuterrarium/``.

    This fixture is the last line of defence.
    """
    # ``setenv`` (not ``setdefault``) so we deterministically override
    # any inherited value from the operator's shell — the inherited
    # ``KT_CONFIG_DIR`` could itself point at the real config and
    # bypass the autouse intent.
    # Beside the folder of the test, which is empty when it begins.
    home = tmp_path.with_name(f"{tmp_path.name}-config")
    request.node.stash[_CONFIG_HOME] = home
    # A KT was used with it before, so that the sessions a test puts there are its own.
    # The folder is there first: what an earlier test left running writes to that of now.
    earlier = home / "logs" / "earlier.log"
    # the thread that writes the log may be making it too
    earlier.parent.mkdir(parents=True, exist_ok=True)
    earlier.touch()
    os.utime(earlier, (0, 0))
    protection.setenv("KT_CONFIG_DIR", str(home))
    protection.delenv("KT_SERVER_RUN_DIR", raising=False)
    # ``setenv`` first: what a test starts through the launcher ends with the test.
    protection.setenv("KT_LAUNCHER_EXEC", "")
    protection.delenv("KT_LAUNCHER_EXEC")
    # Summaries default to the llm source, which would consume ScriptedLLM entries.
    protection.setenv("KT_SESSION_SUMMARY_SOURCE", "heuristic")
    yield
    # The live-session list keeps one open file per config dir; close it so tmp cleanup can delete it.
    live = sys.modules.get("kohakuterrarium.studio.sessions.live.registry")
    if live is not None:
        live.close_all()


@pytest.fixture(autouse=True)
def _creatures_in_this_process(request, tmp_path, protection):
    """Creatures run where a test can reach them; a server of the e2e tier runs as shipped."""
    if _E2E_DIR in Path(request.node.path).parents:
        protection.delenv("KT_NODE_PROCESS", raising=False)
    else:
        protection.setenv("KT_NODE_PROCESS", "same")


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path_factory, protection):
    """Give every test a private home and temp root under a uuid-named folder.

    HOME / USERPROFILE / XDG dirs and TMP / TEMP / TMPDIR (inherited by child
    processes) plus ``tempfile.tempdir`` point inside it, so concurrent workers
    and concurrent CI jobs never share a path. The folder sits beside, not
    inside, the test's ``tmp_path``.
    """
    root = tmp_path_factory.mktemp(f"kt-{uuid.uuid4().hex[:12]}", numbered=False)
    home = root / "home"
    temp = root / "tmp"
    home.mkdir()
    temp.mkdir()
    for name in ("HOME", "USERPROFILE"):
        protection.setenv(name, str(home))
    for name, sub in (
        ("XDG_CONFIG_HOME", ".config"),
        ("XDG_DATA_HOME", ".local/share"),
        ("XDG_STATE_HOME", ".local/state"),
        ("XDG_CACHE_HOME", ".cache"),
    ):
        protection.setenv(name, str(home / sub))
    protection.setenv("CODEX_HOME", str(home / ".codex"))
    for name in ("TMPDIR", "TEMP", "TMP"):
        protection.setenv(name, str(temp))
    protection.setattr(tempfile, "tempdir", str(temp))
    return root


@pytest.fixture(autouse=True)
def _no_real_user_path(protection):
    """The PATH in the registry of whoever runs the tests is neither read nor written."""
    value = [r"C:\Tools"]
    protection.setattr(user_path, "_read_registry_path", lambda: value[0])
    protection.setattr(
        user_path, "_write_registry_path", lambda new: value.__setitem__(0, new)
    )


@pytest.fixture(autouse=True)
def login_registry(protection):
    """What starts at the login of whoever runs the tests, and the list of their apps, is
    neither read nor written."""
    fake = FakeWinreg()
    protection.setattr(login_entries, "winreg", fake)
    protection.setattr(listing, "winreg", fake)
    return fake


@pytest.fixture(autouse=True)
def _no_real_provider_login(protection):
    """Make a test fail loudly instead of opening a real provider login."""

    async def _refuse(*args, **kwargs):
        raise AssertionError("a test tried to start a real provider login")

    def _no_browser(url, *args, **kwargs):
        raise AssertionError(f"a test tried to open a browser: {url}")

    protection.setattr("kohakuterrarium.llm.codex.sign_in.flow.oauth_login", _refuse)
    protection.setattr("webbrowser.open", _no_browser)


@pytest.fixture(autouse=True)
def _no_inherited_provider_keys(protection):
    """Hide the operator's provider API keys (``OPENAI_API_KEY`` ...) from tests.

    ``get_api_key`` falls back to these variables, so an operator shell with a
    real key changes results. A test that needs a key sets it itself.
    """
    for name in set(PROVIDER_KEY_MAP.values()) | set(CATALOG_KEY_ENVS.values()):
        protection.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _llm_seam(request, protection):
    """Route every provider factory to ``ScriptedLLM`` and refuse real providers.

    ``@pytest.mark.real_llm_provider`` lifts both for a test that builds
    provider classes against fake transports.
    """
    if request.node.get_closest_marker("real_llm_provider") is None:
        install_llm_seam(protection)
        forbid_real_providers(protection.setattr)


@pytest.fixture(autouse=True)
def _block_network(request):
    """Block non-loopback sockets unless the test is marked ``allow_network``."""
    _NETWORK_GUARD["blocked"] = request.node.get_closest_marker("allow_network") is None
    yield
    _NETWORK_GUARD["blocked"] = False


@pytest.fixture(autouse=True)
def _resume_window_shadow(protection):
    """Every digest-backed resume and compaction must agree with the whole log."""
    protection.setattr(
        "kohakuterrarium.session.resume.resume.read_log_end",
        resume_shadow.shadowed_read_log_end,
    )
    protection.setattr(
        "kohakuterrarium.core.compact.branch._indexed_compact_inputs",
        resume_shadow.shadowed_compact_inputs,
    )
    protection.setattr(
        "kohakuterrarium.session.conversation.message_history._indexed_turn_content",
        resume_shadow.shadowed_turn_content,
    )
    protection.setattr(
        "kohakuterrarium.core.agent.history.messages.prepare_beside",
        resume_shadow.shadowed_prepare_beside,
    )
    # Small sessions must still cross a mark, or no test would read only an end.
    protection.setattr("kohakuterrarium.session.store.events.digest.MARK_EVERY", 2)
    resume_shadow.FAILURES.clear()
    yield
    failures = list(resume_shadow.FAILURES)
    resume_shadow.FAILURES.clear()
    assert not failures, failures


@pytest.fixture
def native_image_gen(monkeypatch):
    """Make ``image_gen`` provider-native (catalog and Codex translation).

    The shipped tool runs locally, so tests of the native-tool machinery opt in.
    """
    from kohakuterrarium.builtins import tool_catalog
    from kohakuterrarium.llm.codex.provider import CodexOAuthProvider
    from tests.helpers.models.native_image_gen import (
        NativeImageGenTool,
        translate_image_gen_tool,
    )

    # Importing the shipped tool registers it, so that has to come first.
    tool_catalog.get_builtin_tool("image_gen")
    monkeypatch.setitem(tool_catalog._BUILTIN_TOOLS, "image_gen", NativeImageGenTool)
    monkeypatch.setattr(
        CodexOAuthProvider,
        "translate_provider_native_tool",
        lambda self, tool: translate_image_gen_tool(tool),
    )
    return NativeImageGenTool
