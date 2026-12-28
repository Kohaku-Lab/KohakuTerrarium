"""The WSL place: its state, setting it up, and what a desk is started with."""

import io
import json
import sys
import tarfile
from pathlib import PureWindowsPath

import pytest

from kohakuterrarium.computer.errors import PlaceUnavailableError, ScreenLostError
from kohakuterrarium.computer.linux.wsl import command as command_module
from kohakuterrarium.computer.linux.wsl import distribution as distribution_module
from kohakuterrarium.computer.linux.wsl import entries
from kohakuterrarium.computer.linux.wsl import place as place_module
from kohakuterrarium.computer.linux.wsl.command import WslError, inside, wsl_text
from kohakuterrarium.computer.linux.wsl.place import WslPlace
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    Desk,
    PlaceState,
)
from kohakuterrarium.utils.policies import FolderLimits


class FakeWsl:
    """A Windows with some distributions; remembers every command."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, ...]] = []
        self.inside: list[tuple[str, ...]] = []
        self.distributions = ["Ubuntu"]
        self.installed = True
        self.after_install = True
        self.packages_fail = self.reader_fails = self.network_gone = False
        self.given: list[bytes] = []
        self.version = ""
        self.listing = ""

    async def wsl(self, *args, timeout=None, temp=None):
        self.asked.append(args)
        if temp is not None:
            (temp / "Debian.wsl").write_bytes(b"part")
        match args:
            case ("--status",) if not self.installed:
                raise WslError("wsl --status: 50")
            case ("--list", "--quiet"):
                return "\r\n".join(self.distributions)
            case ("--install", "--no-distribution"):
                self.installed = self.after_install
            case ("--install", _, "--name", _, *_) if self.network_gone:
                raise WslError("wsl --install: the server name was not found")
            case ("--install", _, "--name", name, *_):
                self.distributions.append(name)
            case ("--unregister", name):
                self.distributions.remove(name)
        return ""

    async def run_inside(
        self, name, *command, variables=None, input=None, timeout=None
    ):
        assert name in self.distributions
        self.inside.append(command)
        if input is not None:
            self.given.append(input)
        if command[-1].endswith("packages.sh") and self.packages_fail:
            raise WslError("sh in x: no space left")
        if command[-1].endswith("reader.sh") and self.reader_fails:
            raise WslError("sh in x: could not resolve host")
        if command[-1] == "list":
            return self.listing
        if command[0] == "tar":
            with tarfile.open(fileobj=io.BytesIO(input)) as archive:
                self.version = archive.extractfile("kt-system/version").read().decode()
        return self.version if "version" in command[-1] else ""


class FakeRunning:
    alive = True
    said = ""
    started: list[list[str]] = []

    @classmethod
    async def start(cls, argv):
        cls.started.append(argv)
        return cls()


@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    fake = FakeWsl()
    monkeypatch.setattr(place_module.sys, "platform", "win32")
    for module in (place_module, distribution_module):
        monkeypatch.setattr(module, "wsl", fake.wsl)
        monkeypatch.setattr(module, "run_inside", fake.run_inside)
    for module in (place_module, command_module):
        monkeypatch.setattr(module, "wsl_program", lambda: "wsl.exe")
    monkeypatch.setattr(FakeRunning, "started", [])
    monkeypatch.setattr(FakeRunning, "alive", True)
    monkeypatch.setattr(place_module, "_Running", FakeRunning)

    async def connect(argv):
        return argv

    monkeypatch.setattr(place_module.LinuxScreen, "connect", connect)
    return fake


async def _ready(place):
    await place.set_up(lambda stage: None)
    return place


async def test_the_state_from_nothing_to_ready(fake, monkeypatch):
    place, stages = WslPlace(), []
    state = await place.state()
    assert (state.status, state.reason) == (CAN_SET_UP, "system_missing")
    await place.set_up(stages.append)
    assert (await place.state()).status == READY
    assert stages == ["getting Debian", "installing programs"]
    # the user's own distribution is still there and nothing was done with it
    assert fake.distributions == ["Ubuntu", place.distribution.name]
    assert not any("Ubuntu" in args or "--set-default" in args for args in fake.asked)
    # windows, drives and programs are closed before anything of a creature runs
    assert b"[interop]\nenabled=false" in fake.given[0]
    assert b"guiApplications=false" in fake.given[0]
    monkeypatch.setattr(place_module.sys, "platform", "linux")
    assert (await place.state()).reason == "not_windows"


async def test_a_download_that_was_cut_off_leaves_nothing(fake):
    fake.network_gone = True
    place = WslPlace()
    folder = place.distribution.folder
    # what stays when KohakuTerrarium itself ends in the middle
    (folder / "fetched").mkdir(parents=True)
    (folder / "fetched" / "Debian.wsl").write_bytes(b"old part")
    with pytest.raises(PlaceUnavailableError, match="name was not found"):
        await place.set_up(lambda stage: None)
    assert list(folder.iterdir()) == []
    fake.network_gone = False
    await _ready(place)
    assert [path.name for path in folder.iterdir()] == ["programs"]


async def test_programs_that_failed_are_installed_at_the_next_try(fake):
    fake.packages_fail = True
    place = WslPlace()
    with pytest.raises(PlaceUnavailableError, match="no space left"):
        await place.set_up(lambda stage: None)
    state = await place.state()
    assert state.status == CAN_SET_UP and "no space left" in state.detail
    fake.packages_fail = False
    await _ready(place)
    installs = [args for args in fake.asked if args[0] == "--install"]
    assert len(installs) == 1 and (await place.state()).status == READY


async def test_an_older_desktop_works_until_it_is_set_up_again(fake, monkeypatch):
    place = await _ready(WslPlace())
    monkeypatch.setattr(distribution_module, "packages_version", lambda: "newer")
    state = await place.state()
    assert (state.status, state.reason) == (READY, "system_older")
    await place.open(Desk("s1", "alice"))
    fake.packages_fail = True
    with pytest.raises(PlaceUnavailableError, match="no space left"):
        await place.set_up(lambda stage: None)
    state = await place.state()
    assert state.status == READY and "no space left" in state.detail
    fake.packages_fail = False
    await _ready(place)
    assert await place.state() == PlaceState(READY)


async def test_without_the_reader_the_desktop_is_there_and_can_get_it(fake):
    fake.reader_fails = True
    place = WslPlace()
    with pytest.raises(PlaceUnavailableError, match="could not resolve host"):
        await place.set_up(lambda stage: None)
    state = await place.state()
    assert (state.status, state.reason) == (READY, "system_older")
    fake.reader_fails = False
    await _ready(place)
    assert await place.state() == PlaceState(READY)


async def test_wsl_itself_is_installed_first(fake):
    fake.installed = fake.after_install = False
    place = WslPlace()
    assert (await place.state()).reason == "wsl_not_installed"
    with pytest.raises(PlaceUnavailableError, match="Restart Windows"):
        await place.set_up(lambda stage: None)
    assert "Restart Windows" in (await place.state()).detail
    fake.installed = True
    await _ready(place)
    assert (await place.state()).status == READY


# What the wsl.exe of a Chinese Windows without WSL says, whatever WSL_UTF8 asks for.
MISSING = (
    "一上未安装适用于 Linux 的 Windows 子系统。"
    "可通过运行 “wsl.exe --install” 进行安装。\r\n"
)


@pytest.mark.parametrize("status", [50, 0], ids=["status-fails", "status-says-nothing"])
async def test_a_windows_without_wsl_is_told_how_to_get_it(
    monkeypatch, tmp_path, status
):
    """The program is a stand-in; what it writes goes the way of the real one."""
    program = tmp_path / "wsl.py"
    program.write_text(
        "import sys\n"
        f"sys.stdout.buffer.write({MISSING.encode('utf-16-le')!r})\n"
        f"sys.exit({status} if '--status' in sys.argv else 50)\n"
    )
    started = command_module.run_command

    async def run(argv, **options):
        return await started([sys.executable, str(program), *argv[1:]], **options)

    monkeypatch.setattr(command_module, "run_command", run)
    monkeypatch.setattr(place_module.sys, "platform", "win32")
    for module in (place_module, command_module):
        monkeypatch.setattr(module, "wsl_program", lambda: "wsl.exe")
    with pytest.raises(WslError) as told:
        await command_module.wsl("--list", "--quiet")
    assert str(told.value) == f"wsl --list: {MISSING.strip()}"
    place = WslPlace()
    with pytest.raises(PlaceUnavailableError):
        await place.set_up(lambda stage: None)
    state = await place.state()
    assert state.status == CAN_SET_UP
    assert state.detail == place_module.NOT_INSTALLED


@pytest.mark.parametrize(
    ("raw", "text"),
    [
        (b"", ""),
        ("桌面\n".encode(), "桌面\n"),
        (MISSING.encode("utf-16-le"), MISSING),
        # the end of a longer one, cut in the middle of a letter
        (MISSING.encode("utf-16-le")[1:], "N" + MISSING[1:]),
        # a program inside, and then wsl.exe itself
        ("café\n".encode() + MISSING.encode("utf-16-le"), "café\n" + MISSING),
        ("cafe\n".encode() + MISSING.encode("utf-16-le"), "cafe\n" + MISSING),
    ],
    ids=["nothing", "utf-8", "utf-16", "cut", "both", "both-at-an-odd-place"],
)
def test_what_wsl_writes_is_read_as_it_was_written(raw, text):
    assert wsl_text(raw) == text


@pytest.mark.parametrize(
    ("folder", "drive", "inner"),
    [
        (r"C:\work, 2\a; b", "C:", "work, 2/a; b"),
        ("D:\\", "D:", "."),
        (r"\\server\share\a, b", r"\\server\share", "a, b"),
        (None, "", "."),
    ],
)
def test_the_drive_and_the_folder_in_it_are_given_apart(folder, drive, inner):
    path = folder and PureWindowsPath(folder)
    start = WslPlace()._start_command("desk-1", Desk("s1", "alice", path))
    assert f"DRIVE={drive}" in start and f"FOLDER={inner}" in start


async def test_a_desk_starts_with_nothing_of_the_users_desktop(fake, tmp_path):
    place = await _ready(WslPlace())
    desk = Desk("s1", "alice", folder=tmp_path, network=False)
    entered = await place.open(desk)
    (start,) = FakeRunning.started
    name = place.desk_id(desk)
    assert start[-2:] == ["start", name] and entered[-2:] == ["enter", name]
    inner = tmp_path.relative_to(tmp_path.anchor).as_posix()
    assert f"FOLDER={inner}" in start and "NETWORK=no" in start
    for argv in (start, entered):
        # an empty environment: WSL would name the user's own screen in it
        assert argv[argv.index("--exec") + 1 :][:2] == ["env", "-i"]
        assert "DISPLAY=:7" in argv
    await place.open(desk)
    assert len(FakeRunning.started) == 1


async def test_the_scripts_are_copied_once_for_a_version(fake):
    place = await _ready(WslPlace())
    copied = [command for command in fake.inside if command[0] == "tar"]
    again = WslPlace()
    await again.open(Desk("s1", "alice"))
    assert len(copied) == 1
    assert [c for c in fake.inside if c[0] == "tar"] == copied
    fake.version = "older"
    await WslPlace().open(Desk("s1", "alice"))
    assert len([c for c in fake.inside if c[0] == "tar"]) == 2
    assert place.distribution.name == again.distribution.name


async def test_a_desk_that_does_not_start_says_why(fake, monkeypatch, tmp_path):
    place = await _ready(WslPlace())
    with pytest.raises(PlaceUnavailableError, match="gone does not exist"):
        await place.open(Desk("s1", "alice", folder=tmp_path / "gone"))
    assert FakeRunning.started == []

    async def lost(argv):
        raise ScreenLostError("the connection to the screen ended")

    monkeypatch.setattr(place_module.LinuxScreen, "connect", lost)
    with pytest.raises(ScreenLostError):
        await place.open(Desk("s1", "alice"))
    monkeypatch.setattr(FakeRunning, "alive", False)
    monkeypatch.setattr(FakeRunning, "said", "mount: wrong fs type\n")
    with pytest.raises(PlaceUnavailableError, match="mount: wrong fs type"):
        await place.open(Desk("s1", "alice"))


async def test_listing_and_deleting_desks(fake):
    place = WslPlace()
    assert await place.desks() == [] and fake.inside == []
    await _ready(place)
    about = json.dumps({"session": "s1", "creature": "al\tice"})
    fake.listing = (
        f"desk-1\tyes\t2048\t2026-12-23T10:00:00Z\t{about}\n"
        f"desk-2\tno\t\t2026-12-23T10:00:00Z\t{about}\n"
    )
    first, second = await place.desks()
    assert (first.running, first.size_bytes, first.creature) == (True, 2048, "al\tice")
    assert (second.running, second.size_bytes) == (False, None)
    await place.remove("desk-3")
    assert not any("remove" in command for command in fake.inside)
    await place.remove("desk-2")
    assert fake.inside[-1][-2:] == ("remove", "desk-2")
    place.distribution.folder.joinpath("programs").write_text("older")
    fake.packages_fail = True
    with pytest.raises(PlaceUnavailableError):
        await place.set_up(lambda stage: None)
    await place.clear()
    assert fake.distributions == ["Ubuntu"]
    state = await place.state()
    # a failure of what is deleted is not told any more
    assert (state.status, state.detail) == (CAN_SET_UP, "")


async def test_deleting_where_wsl_was_never_used_finds_nothing(fake, monkeypatch):
    monkeypatch.setattr(entries, "LIST", r"Software\KohakuTerrarium\no such key")
    place = WslPlace()
    await place.clear()
    assert (await place.state()).status == CAN_SET_UP


async def test_only_the_entries_of_our_own_system_are_deleted(monkeypatch, tmp_path):
    def known(name):
        paths = [tmp_path / f"{name}.lnk", tmp_path / f"{name}.json"]
        for path in paths:
            path.touch()
        given = zip(entries.ENTRIES, map(str, paths), strict=True)
        return {"DistributionName": name, **dict(given)}

    # Docker's own has neither, and another program may have deleted one of ours
    listed = [known("Ubuntu"), {"DistributionName": "docker"}, known("KohakuTerrarium")]
    monkeypatch.setattr(entries, "distributions", lambda: iter(listed))
    (tmp_path / "KohakuTerrarium.lnk").unlink()
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    programs = tmp_path / "roaming" / entries.PROGRAMS
    for name in ("Ubuntu", "KohakuTerrarium"):
        (programs / name).mkdir(parents=True)
    entries.hide("KohakuTerrarium")
    left = {path.name for path in tmp_path.iterdir()} - {"roaming"}
    assert left == {"Ubuntu.json", "Ubuntu.lnk"}
    assert [path.name for path in programs.iterdir()] == ["Ubuntu"]


async def test_without_wsl_there_is_no_place_and_no_desk(fake, monkeypatch):
    monkeypatch.setattr(place_module, "wsl_program", lambda: None)
    state = await WslPlace().state()
    assert (state.status, state.reason) == (NOT_HERE, "wsl_missing")
    assert await WslPlace().desks() == []


def test_a_command_inside_goes_past_the_shell():
    argv = inside("X", "sh", "-c", "a b", TZ="<+08>-8")
    assert argv[1:3] == ["--distribution", "X"] and argv[-3:] == ["sh", "-c", "a b"]
    assert "--exec" in argv and "TZ=<+08>-8" in argv


@pytest.mark.parametrize(
    ("limits", "told"),
    [
        (FolderLimits(), {"NETWORK=yes", "WRITES=yes", "HIDDEN="}),
        (
            FolderLimits(network=False, writes=False, hidden=(".env", "a b")),
            {"NETWORK=no", "WRITES=no", "HIDDEN=.env|a b"},
        ),
        (FolderLimits(reads=False), {"DRIVE=", "FOLDER=."}),
    ],
)
async def test_a_desk_is_started_with_what_the_sandbox_leaves(
    fake, tmp_path, limits, told
):
    place = await _ready(WslPlace())
    await place.open(Desk("s1", "alice", folder=tmp_path, limits=limits))
    assert told <= set(FakeRunning.started[-1])
