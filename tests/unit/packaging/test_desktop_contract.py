"""The Rust shell, the Python server and the page share names nothing else checks.

Each case reads both sides, so a name changed on one of them fails here instead
of in an installed app.
"""

import argparse
import json
import re
import runpy
import subprocess
import sys

import pytest
import yaml

from kohakuterrarium.cli import open_in_app
from kohakuterrarium.cli.commands import COMMANDS
from kohakuterrarium.cli.parser.server import add_run_server, add_serve_subparser
from kohakuterrarium.cli.serve.serve import KEPT_OPTIONS
from kohakuterrarium.hosting import desktop_launch
from kohakuterrarium.hosting import ending
from kohakuterrarium.hosting.at_login.server import ServerStart
from kohakuterrarium.hosting.at_login.worker import LoginStart
from kohakuterrarium.hosting.installs.shims import SHIM_SUBCOMMANDS
from kohakuterrarium.launcher import leave_app, listing, package_install
from kohakuterrarium.session.files import name_with_version
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from tests.helpers.scripts import ROOT
from tests.helpers.system.installer import run_installer

TAURI = ROOT / "packaging" / "desktop" / "src-tauri"
SRC = ROOT / "src" / "kohakuterrarium"
PAGE = ROOT / "src" / "kohakuterrarium-frontend" / "src"
WINDOWS = {
    "main.json": ["main"],
    "overlay.json": ["overlay-*"],
    "popout.json": ["popout-*"],
}


def _rust(name: str) -> str:
    return (TAURI / "src" / name).read_text(encoding="utf-8")


def _page(name: str) -> str:
    return (PAGE / name).read_text(encoding="utf-8")


def _json(name: str) -> dict:
    return json.loads((TAURI / name).read_text(encoding="utf-8"))


def _rust_const(file: str, name: str) -> str:
    match = re.search(rf'const {name}: &str = "([^"]+)";', _rust(file))
    assert match, f"{name} not found in {file}"
    return match[1]


def test_the_shell_gives_the_server_the_time_it_may_take_to_save():
    """A shorter wait would kill it in the middle of saving the sessions."""
    limit = re.search(
        r"END_TIMEOUT: Duration = Duration::from_secs\((\d+)\)", _rust("backend.rs")
    )
    assert float(limit[1]) == ending.END_SECONDS


def _all_rust(pattern: str) -> set[str]:
    found = set()
    for module in (TAURI / "src").rglob("*.rs"):
        found |= set(re.findall(pattern, module.read_text(encoding="utf-8")))
    return found


def _allowed(name: str) -> set[str]:
    return {
        item.removeprefix("allow-").replace("-", "_")
        for item in _json(f"capabilities/{name}")["permissions"]
        if item.startswith("allow-")
    }


@pytest.mark.parametrize(
    ("rust", "const", "page", "page_const"),
    [
        (
            "files.rs",
            "DROP_EVENT",
            "platform/desktop/useDesktopFileDrop.js",
            "FILE_DROP_EVENT",
        ),
        (
            "menu.rs",
            "MENU_EVENT",
            "features/shell/desktop/useDesktopMenu.js",
            "MENU_EVENT",
        ),
        (
            "opens.rs",
            "OPEN_EVENT",
            "features/shell/desktop/useDesktopOpen.js",
            "OPEN_EVENT",
        ),
        (
            "tray.rs",
            "TRAY_ITEM_EVENT",
            "ext/kinds/actions/trayItems.js",
            "TRAY_ITEM_EVENT",
        ),
        (
            "popout.rs",
            "POPOUT_PARAM",
            "features/shell/popout/popout.js",
            "POPOUT_PARAM",
        ),
        (
            "popout.rs",
            "LABEL_PREFIX",
            "features/shell/popout/popout.js",
            "POPOUT_LABEL_PREFIX",
        ),
        (
            "overlay.rs",
            "OVERLAY_PARAM",
            "ext/overlay/overlayWindows.js",
            "OVERLAY_PARAM",
        ),
        (
            "overlay.rs",
            "LABEL_PREFIX",
            "ext/overlay/overlayWindows.js",
            "WINDOW_LABEL_PREFIX",
        ),
    ],
    ids=lambda value: value if value.isupper() else "",
)
def test_the_page_knows_a_name_of_the_shell(rust, const, page, page_const):
    assert f'{page_const} = "{_rust_const(rust, const)}"' in _page(page)


@pytest.mark.parametrize(
    ("rust", "said", "page", "handled"),
    [
        (
            "files.rs",
            r'json!\(\{ "phase": "(\w+)"',
            "platform/desktop/useDesktopFileDrop.js",
            r'phase === "(\w+)"',
        ),
        (
            "opens.rs",
            r'^\s+"(session|workspace)"$',
            "features/shell/desktop/useDesktopOpen.js",
            r'kind [!=]== "(\w+)"',
        ),
        (
            "commands.rs",
            r'"(\w+)": (?:true|cfg!\()',
            "features/attention/store/useAttentionEffects.js",
            r"hostCapabilities\?\.(\w+) !== true",
        ),
    ],
    ids=["file-drop", "open", "capabilities"],
)
def test_what_the_page_waits_for_the_shell_says(rust, said, page, handled):
    waited = set(re.findall(handled, _page(page)))
    assert waited and waited <= set(re.findall(said, _rust(rust), re.MULTILINE))


def test_the_page_handles_every_menu_item():
    page = _page("features/shell/desktop/useDesktopMenu.js")
    items = re.findall(r'^\s*\("([a-z-]+)", "[^"]+", ', _rust("menu.rs"), re.MULTILINE)
    missing = [i for i in items if not re.search(rf'(?:^|\s)"?{re.escape(i)}"?:', page)]
    assert items and not missing


def test_the_protocol_version_is_the_same_in_shell_page_and_server():
    sides = {
        r"PROTOCOL: u32 = (\d+);": _rust("commands.rs"),
        r"DESKTOP_PROTOCOL = (\d+)": _page("platform/desktop/hostBridge.js"),
        r'"protocol": (\d+)': (SRC / "serving/desktop/attention.py").read_text("utf-8"),
    }
    assert len({re.search(pattern, text)[1] for pattern, text in sides.items()}) == 1


def test_the_shell_starts_the_server_the_way_python_expects():
    for name in ("LAUNCH_ENV", "QUERY_PARAM"):
        assert _rust_const("backend.rs", name) == getattr(desktop_launch, name)
    backend = _rust("backend.rs")
    module = re.search(r'"kohakuterrarium\.(launcher\.[a-z_]+)"\.into\(\)', backend)
    assert (SRC / module[1].replace(".", "/")).with_suffix(".py").is_file()
    readers = {
        "KT_PYTHON": "utils/process/interpreter.py",
        "KT_BUNDLED_RELEASE_DIR": "launcher/paths.py",
        "KT_BOOTSTRAP_DIR": "launcher/paths.py",
    }
    for name, reader in readers.items():
        assert f'"{name}"' in backend
        assert f'"{name}"' in (SRC / reader).read_text(encoding="utf-8")


def test_the_shell_finds_the_folders_the_installer_ships():
    shipped = _json("tauri.conf.json")["bundle"]["resources"]
    assert set(shipped.values()) == {"python", "bootstrap", "bundled-release"}
    for source, name in shipped.items():
        assert (TAURI / source).is_dir(), f"{source} must exist for the build"
        assert f'"{name}"' in _rust("backend.rs")


def test_every_command_is_declared_allowed_and_registered():
    declared = _all_rust(r"#\[tauri::command\]\s*pub (?:async )?fn ([a-z_]+)\(")
    build = (TAURI / "build.rs").read_text(encoding="utf-8")
    handler = _rust("lib.rs").split("generate_handler![")[1].split("])", 1)[0]
    assert declared == set(re.findall(r'"([a-z_]+)",', build))
    assert declared == set(re.findall(r"[a-z_]+::([a-z_]+),", handler))
    assert declared == set().union(*map(_allowed, WINDOWS))


def test_commands_the_page_calls_exist_in_the_shell():
    bridge = _page("platform/desktop/hostBridge.js")
    called = set(re.findall(r'(?:hostSupports|call)\(\s*"([a-z_]+)"', bridge))
    assert called and called <= _all_rust(r"pub (?:async )?fn ([a-z_]+)\(")
    assert '"set_tray_items"' in bridge
    assert "set_tray_items" in _allowed("main.json")


def test_secondary_windows_may_only_call_commands_that_act_on_themselves():
    powerful = {
        "open_overlay_window",
        "open_popout_window",
        "close_overlay_window",
        "install_shell_update",
        "set_autostart",
        "show_notification",
        "set_summon_shortcut",
        "set_close_to_tray",
        "take_pending_opens",
        "restart_backend",
    }
    assert powerful <= _allowed("main.json") | _allowed("overlay.json")
    assert _allowed("overlay.json") & powerful == {"close_overlay_window"}
    assert not _allowed("popout.json") & powerful


@pytest.mark.parametrize("name", WINDOWS)
def test_only_the_page_of_the_app_may_call_the_shell(name):
    capability = _json(f"capabilities/{name}")
    # The port is known only once the server runs; rights.rs lets that one in then.
    assert "remote" not in capability
    assert f'include_str!("../capabilities/{name}")' in _rust("rights.rs")
    assert capability["windows"] == WINDOWS[name]


def test_the_system_opens_the_session_files_kt_writes_with_the_app():
    associations = _json("tauri.conf.json")["bundle"]["fileAssociations"]
    extensions = {extension for item in associations for extension in item["ext"]}
    now = name_with_version("s.kohakutr", FORMAT_VERSION).removeprefix("s.")
    assert extensions == {"kohakutr", now}
    session = _rust_const("opens.rs", "SESSION_EXTENSION")
    assert open_in_app.SESSION_SUFFIX == f".{session}" == ".kohakutr"


def test_kt_open_finds_the_shell_by_the_record_it_writes():
    record = _rust_const("runtime/mod.rs", "SHELL_RECORD")
    assert record == open_in_app.SHELL_RECORD
    assert 'json!({ "exe": exe })' in _rust("runtime/mod.rs")


def test_the_uninstaller_removes_every_explorer_entry_the_app_can_add():
    hooks = _json("tauri.conf.json")["bundle"]["windows"]["nsis"]["installerHooks"]
    _, removed = (TAURI / hooks).read_text("utf-8").split("NSIS_HOOK_POSTUNINSTALL")
    parents = re.findall(r'\(r"([^"]+)", "%[1V]"\)', _rust("os/explorer.rs"))
    assert len(parents) == 2
    verb = _rust_const("os/explorer.rs", "VERB")
    for parent in parents:
        key = rf"Software\Classes\{parent}\{verb}"
        assert f'DeleteRegKey HKCU "{key}"' in removed


@pytest.mark.parametrize("kind", [LoginStart, ServerStart])
def test_the_installer_knows_what_starts_at_login_from_the_app(kind):
    """One it does not know holds the files open, or stays after the app is gone."""
    script = (TAURI / "installer.ps1").read_text(encoding="utf-8")
    ends = re.search(r"CommandLine -match '([^']+)'", script)[1]
    removes = re.search(r"\$name -notmatch '([^']+)'", script)[1]
    assert re.search(ends, f'"C:\\App\\x.exe" "C:\\kt\\{kind.FOLDER}\\keeper.py"')
    assert re.search(removes, f"{kind.PREFIX}0123456789ab")


def test_setup_ends_the_server_that_runs_from_the_app():
    """One it does not know holds the files open, and setup cannot replace them."""
    script = (TAURI / "installer.ps1").read_text(encoding="utf-8")
    ends = script.split("function Stop-Server")[1]
    name = re.search(r"CommandLine -match '([^']+)'", ends)[1]
    assert COMMANDS[name].runs == "serve.serve:run_server_internal"


def test_the_installer_asks_the_app_to_end_by_the_name_the_shell_listens_to():
    """With another name Windows ends the app by force, and nothing is saved."""
    script = (TAURI / "installer.ps1").read_text(encoding="utf-8")
    shell = (TAURI / "src/os/stop.rs").read_text(encoding="utf-8")
    name = re.search(r'const NAME: &str = "([^"]+)"', shell)[1].replace("\\\\", "\\")
    assert f'"{name}$($_.ProcessId)"' in script


@pytest.mark.parametrize(
    "hook, ends", [("PREINSTALL", "before-install"), ("PREUNINSTALL", "before")]
)
def test_setup_asks_about_the_open_app_before_it_ends_anything(hook, ends):
    """The bundler asks after the hook: a Cancel there leaves servers and workers ended."""
    hooks = (TAURI / "nsis-hooks.nsh").read_text(encoding="utf-8")
    ours = hooks.split(f"!macro NSIS_HOOK_{hook}\n")[1].split("!macroend")[0]
    asks = ours.index("!insertmacro CheckIfAppIsRunning")
    assert asks < ours.index(f'!insertmacro KT_RUN "{ends}"')


def test_setup_knows_the_servers_it_starts_again():
    """A name of ours it does not know is no error: that server just stays away."""
    script = (TAURI / "installer.ps1").read_text(encoding="utf-8")
    hooks = (TAURI / "nsis-hooks.nsh").read_text(encoding="utf-8")
    wix = (TAURI / "msi-hooks.wxs").read_text(encoding="utf-8")
    asked = set(re.findall(r'!insertmacro KT_(?:RUN|ASK) "([a-z-]+)"', hooks))
    assert (of_msi := set(re.findall(r"\$a = '([a-z-]+)'", wix)))
    asked |= of_msi
    known = set(re.findall(r"^    '([a-z-]+)' \{", script, re.M))
    assert asked <= known, asked - known
    assert "__serve-at-login" in script and "__serve-at-login" in COMMANDS
    parser = argparse.ArgumentParser()
    add_run_server(parser.add_subparsers())
    line = "__run-server --state-path web.json --idle-exit 5"
    args = parser.parse_args(line.split())
    assert (args.state_path, args.idle_exit) == ("web.json", 5)
    assert "--state-path " in script and " --idle-exit " in script


@pytest.mark.skipif(sys.platform != "win32", reason="the installer of Windows")
@pytest.mark.parametrize("version", [2, 3])
def test_setup_starts_a_server_with_the_options_it_had(version, tmp_path):
    """The release that starts it can be another KT, so nothing but options is handed on."""
    asked = {
        "host": "0.0.0.0",
        "port": 8106,
        "dev": True,
        "log_level": "WARNING",
        "mode": "lab-host",
        "lab_bind": "127.0.0.1:8111",
        "lab_token": "a-token",
        "home_dir": "C:\\a folder\\kt",
        "no_resume": True,
    }
    assert set(asked) == set(KEPT_OPTIONS)
    if version == 2:
        asked = {name: asked[name] for name in ("host", "port", "dev", "log_level")}
        state = asked | {"url": "http://0.0.0.0:8106", "cwd": "C:\\"}
    else:
        state = {"home": "C:\\kt", "port": 8107, "given": asked}
    (tmp_path / "web.json").write_text(json.dumps(state), encoding="utf-8")
    code = "Get-Options ([IO.File]::ReadAllText($env:KT_CASE) | ConvertFrom-Json)"
    options = run_installer(code, tmp_path, KT_CASE=str(tmp_path / "web.json")).split(
        "\n"
    )
    parser = argparse.ArgumentParser()
    add_serve_subparser(parser.add_subparsers())
    words = [one.strip('"') for one in options if one]
    args = vars(parser.parse_args(["serve", "start", *words]))
    assert {name: args[name] for name in asked} == asked


@pytest.mark.skipif(sys.platform != "win32", reason="the installer of Windows")
def test_what_setup_writes_for_all_accounts_holds_no_options_or_prompts(tmp_path):
    """Every account of the computer reads that log; the box on the desktop says more."""
    lines = [
        "-m kohakuterrarium run secret/creature --llm secret",
        "-m kohakuterrarium.launcher worker --token secret",
        '-m kohakuterrarium "secret words of a prompt"',
        "-m kohakuterrarium --token secret run",
        "-m kohakuterrarium Secret",
        "-m kohakuterrarium",
        "C:\\work\\secret.py",
    ]
    (tmp_path / "lines.json").write_text(json.dumps(lines), encoding="utf-8")
    code = """
        $id = 900000000  # no process has it
        $lines = [IO.File]::ReadAllText($env:KT_CASE) | ConvertFrom-Json
        $open = foreach ($line in $lines) {
            $id++
            $one = @{ ProcessId = $id; Name = 'python.exe'; CommandLine = "python.exe $line" }
            [pscustomobject] @{ Process = [pscustomobject] $one; Inner = $false }
        }
        function Find-Open { $open }
        function Stop-Process { }
        $first, $second = $open[0..3], $open[4..6]
        $open = $first; Stop-Open
        $open = $second; Stop-Open
        '--'
        Get-Open $first
    """
    said = run_installer(code, tmp_path, KT_CASE=str(tmp_path / "lines.json"))
    logged, shown = said.split("--\n", 1)[0], said.rsplit("--\n", 1)[1]
    assert re.findall(r"^(.+?)  \(PID \d+\)$", logged, re.M) == [
        "kt run",
        "kt worker",
        "kt",
        "kt",
        "kt",
        "kt",
        "python.exe",
    ]
    assert "secret" not in logged.lower()
    assert "kt run secret/creature --llm secret  (PID 900000001)" in shown


def test_both_windows_installers_look_for_the_app_where_the_bundler_writes_it():
    """Under another name the .msi installs into the folder of a removed setup.exe."""
    conf = _json("tauri.conf.json")
    maker = conf["identifier"].split(".")[1]
    place = rf"Software\{maker}\{conf['productName']}"
    built = (TAURI / "Cargo.toml").read_text(encoding="utf-8").split("[[bin]]")[1]
    program = re.search(r'name = "([^"]+)"', built).group(1)
    fragment = TAURI / conf["bundle"]["windows"]["wix"]["fragmentPaths"][0]
    names = fragment.read_text(encoding="utf-8")
    assert set(re.findall(r'Key="(Software\\kohaku[^"]*)"', names, re.I)) == {place}
    app = re.search(r'FileSearch Id="KtSetupApp" Name="([^"]+)"', names)
    assert app[1] == f"{program}.exe"
    listed = (
        rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{conf['productName']}"
    )
    assert f'Key="{listed}" Name="UninstallString"' in names
    assert f"'{place}'" in (TAURI / "installer.ps1").read_text(encoding="utf-8")


def test_the_msi_brings_the_script_as_windows_can_read_it():
    """Read as text of one byte each; another character would break the script."""
    wix = (TAURI / "msi-hooks.wxs").read_text(encoding="utf-8")
    parts = re.findall(
        r'Binary Id="\w+" SourceFile="\$\(sys.SOURCEFILEDIR\)([^"]+)"', wix
    )
    assert len(parts) == 2
    for part in parts:
        script = TAURI / part.replace("\\", "/")
        assert script.read_bytes().isascii(), script.name


def test_an_uninstaller_is_told_that_the_other_installer_takes_its_place():
    """Under two names it says farewell: the kt commands and the version before are gone."""
    hooks = (TAURI / "nsis-hooks.nsh").read_text(encoding="utf-8")
    wix = (TAURI / "msi-hooks.wxs").read_text(encoding="utf-8")
    assert re.search(r'!define KT_REPLACING "([^"]+)"', hooks)[1] == leave_app.REPLACING
    asked = re.search(r'GetOptions} \$R8 "(/\w+)"', hooks)[1]
    given = re.search(r'Id="KtRemoveSetup".* ExeCommand="([^"]+)"', wix)[1].split()
    assert asked in given and "/S" in given
    # NSIS takes all that follows for the folder, spaces too
    assert given[-1].startswith("_?=")


def _bundler() -> str:
    tools = (ROOT / "src/kohakuterrarium-frontend/package.json").read_text("utf-8")
    return json.loads(tools)["devDependencies"]["@tauri-apps/cli"]


def _setup_words() -> dict[str, str]:
    """The file with the words of setup.exe for each of its languages, English first."""
    nsis = _json("tauri.conf.json")["bundle"]["windows"]["nsis"]
    files = nsis["customLanguageFiles"]
    assert list(files) == nsis["languages"] and nsis["languages"][0] == "English"
    return {name: (TAURI / file).read_text("utf-8") for name, file in files.items()}


def test_setup_has_every_word_in_every_language_of_kt():
    """NSIS leaves a window or message empty where a language lacks a word."""
    page = ROOT / "src/kohakuterrarium-frontend/src/platform/i18n/languages.js"
    named = {
        "en": "English",
        "zh-TW": "TradChinese",
        "zh-CN": "SimpChinese",
        "ja": "Japanese",
        "de": "German",
        "ko": "Korean",
    }
    languages = re.findall(r'"([\w-]+)"', page.read_text("utf-8"))
    files = _setup_words()
    assert set(files) == {named[one] for one in languages}

    word = r'^LangString (\S+) \$\{LANG_(\w+)\} "(.+)"$'
    words = {name: re.findall(word, text, re.M) for name, text in files.items()}
    asked = re.findall(r"\$\((kt\w+)\)", (TAURI / "nsis-hooks.nsh").read_text("utf-8"))
    for name, found in words.items():
        # A newer bundler may ask for words that this copy of its file does not have.
        assert f"@tauri-apps/cli {_bundler()} " in files[name], name
        assert {language for _, language, _ in found} == {name.upper()}
        said = {key: text for key, _, text in found}
        assert len(said) == len(found) == len(words["English"]), name
        assert set(asked) <= set(said) == {key for key, *_ in words["English"]}, name
        # installer.ps1 puts the address of the server and the command there.
        assert all(place in said["ktServerStays"] for place in ("{0}", "{1}")), name
        assert "$R7" in said["ktOpenAtInstall"] and "$R7" in said["ktInstalled"], name


def test_the_hooks_of_setup_fit_the_template_of_the_bundler_in_use():
    """A hook its template does not insert is left out of setup.exe without a word.

    ``nsis/installer-<version>.nsi`` is crates/tauri-bundler/src/bundle/windows/nsis/installer.nsi
    of the tag tauri-cli-v<version>; another bundler needs its own.
    """
    kept = ROOT / f"tests/unit/packaging/nsis/installer-{_bundler()}.nsi"
    template = kept.read_text(encoding="utf-8")
    nsis = _json("tauri.conf.json")["bundle"]["windows"]["nsis"]
    ours = (TAURI / nsis["installerHooks"]).read_text(encoding="utf-8")
    ours += "".join(_setup_words().values())

    macros = set(re.findall(r"^!macro (\w+)", ours, re.M))
    assert macros <= set(re.findall(r"!insertmacro (\w+)", ours + template))
    functions = set(re.findall(r"^ *Function (\S+)", ours + template, re.M))
    assert set(re.findall(r"^ *Call (\w+)", ours, re.M)) <= functions

    declared = set(re.findall(r"^Var (\w+)", ours + template, re.M))
    built_in = {
        "INSTDIR",
        "PLUGINSDIR",
        "SYSDIR",
        "TEMP",
        "PROFILE",
        "HWNDPARENT",
        "LANGUAGE",
    }
    registers = {f"{kind}{number}" for kind in ("", "R") for number in range(10)}
    plain = re.sub(r"\$\\[rnt]", " ", ours)
    used = set(re.findall(r"(?<!\$)\$(\w+)", plain, re.ASCII))
    assert used <= declared | built_in | registers

    find = re.search(
        r"^Function FindWixInstall$(.*?)^FunctionEnd", template, re.M | re.S
    )
    assert re.findall(r"StrCpy (\S+) \"SOFTWARE", find[1]) == ["$R6"]


def test_winget_finds_what_the_setup_programs_put_into_the_list_of_apps(tmp_path):
    """With another code winget takes an installed KT for a program it does not know."""
    build = runpy.run_path(str(ROOT / "packaging/terminal/build_setup.py"))
    setup = build["file_name"]("3.0.0")
    for name in (setup, "KohakuTerrarium_3.0.0_x64-setup.exe"):
        (tmp_path / name).write_bytes(name.encode())
    script = ROOT / "packaging/winget/write_manifests.py"
    words = ["--version", "3.0.0", "--assets", str(tmp_path), "--base-url", "https://x"]
    subprocess.run(
        [sys.executable, str(script), *words, "--out", str(tmp_path / "out")],
        check=True,
    )
    said = {
        path.parent.parent.name: yaml.safe_load(path.read_text(encoding="utf-8"))
        for path in tmp_path.glob("out/*/*/*.installer.yaml")
    }
    codes = {name: one["ProductCode"] for name, one in said.items()}
    assert codes == {
        "KohakuLab.kt": listing.KEY.rpartition("\\")[2],
        "KohakuLab.KohakuTerrarium": _json("tauri.conf.json")["productName"],
    }
    kt = said["KohakuLab.kt"]
    assert kt["Installers"][0]["InstallerUrl"] == f"https://x/{setup}"
    assert kt["Commands"] == list(SHIM_SUBCOMMANDS)
    for one in said.values():
        assert "DisplayVersion" not in one["AppsAndFeaturesEntries"][0]
    locales = [
        yaml.safe_load(path.read_text(encoding="utf-8"))
        for path in tmp_path.glob("out/*/*/*.locale.en-US.yaml")
    ]
    addresses = {one["PrivacyUrl"] for one in locales}
    assert addresses == {"https://terrarium.kohaku-lab.org/en/privacy"}
    assert (ROOT / "site/src/pages/privacy.mjs").is_file()
    nsi = (ROOT / "packaging/terminal/setup.nsi").read_text(encoding="utf-8")
    assert listing.KEY in nsi and f"$Terminal\\{listing.UNINSTALLER}" in nsi


def test_every_package_names_a_manager_the_launcher_knows():
    """Of a manager the launcher does not know, its users are told no command."""
    marks = [
        (ROOT / "packaging" / "linux" / "build_packages.py", 2),
        (ROOT / "packaging" / "terminal" / "build_portable.py", 1),
    ]
    for path, count in marks:
        named = re.findall(r'"manager": "([a-z]+)"', path.read_text(encoding="utf-8"))
        assert len(named) == count and set(named) <= set(package_install.UPDATE), path


def test_the_formula_brings_the_commands_kt_shims_writes():
    formula = (ROOT / "packaging/homebrew/templates/Formula/kt.rb").read_text(
        encoding="utf-8"
    )
    wanted = {name: command or "" for name, command in SHIM_SUBCOMMANDS.items()}
    assert dict(re.findall(r'"(kt[a-z-]*)" => "([a-z]*)"', formula)) == wanted
