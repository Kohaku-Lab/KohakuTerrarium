"""The Docker place: its state in words, and the containers it makes and removes."""

import asyncio
import csv
import json
import re
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.linux.docker import command, image, limits, place
from kohakuterrarium.computer.linux.docker.command import (
    DockerError,
    DockerMissingError,
    docker,
)
from kohakuterrarium.computer.linux.docker.place import DockerPlace
from kohakuterrarium.computer.linux.names import home_name
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    SETTING_UP,
    Desk,
    PlaceState,
)
from kohakuterrarium.utils.policies import FolderLimits
from tests.helpers.waiting import wait_until

OLDER = f"{image.REPOSITORY}:older"


class FakeDocker:
    """Answers docker commands from a table of containers."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, ...]] = []
        self.kind: str | Exception = "linux\n"
        self.images = [image.DesktopImage().name]
        self.containers: dict[str, str] = {}
        self.build = asyncio.Event()
        self.build_fails = self.images_stay = False
        # the last stage of the image cannot be made
        self.reader_fails = False
        # the network of each container, and what was covered in it
        self.online: dict[str, bool] = {}
        self.covered: list[tuple[str, ...]] = []
        self.covers = True

    async def __call__(self, *args, input=None, timeout=None, on_line=None):
        self.asked.append(args)
        match args[0]:
            case "info":
                if isinstance(self.kind, Exception):
                    raise self.kind
                return self.kind
            case "image":
                if args[1] == "rm":
                    if self.images_stay:
                        raise DockerError("docker image: it is being used")
                    self.images.remove(args[2])
                return "\n".join(self.images)
            case "build":
                on_line("#5 [desktop 2/7] RUN sh packages.sh")
                await self.build.wait()
                if self.build_fails:
                    raise DockerError("docker build: no space left on device")
                if "reading" in args:
                    on_line("#9 [reading 2/2] RUN sh /opt/kt-system/reader.sh")
                    if self.reader_fails:
                        on_line("#9 0.410 curl: (6) could not resolve host")
                        on_line('#9 ERROR: process "/bin/sh" did not complete')
                        raise DockerError("docker build: failed to solve")
                self.images.insert(0, args[args.index("--tag") + 1])
            case "ps":
                wanted = next((a for a in args if a.startswith("name=")), None)
                if wanted is None:
                    return "\n".join(self.containers)
                return self.containers.get(wanted[len("name=^") : -1], "")
            case "create":
                self.containers[args[args.index("--name") + 1]] = "created"
                self.online[args[args.index("--name") + 1]] = True
            case "network":
                self.online[args[-1]] = args[1] == "connect"
            case "run":
                if not self.covers:
                    raise DockerError("docker run: not permitted")
                self.covered.append(args[args.index("sh", -8) :])
            case "start":
                self.containers[args[1]] = "running"
            case "stop":
                self.containers[args[-1]] = "exited"
            case "rm":
                del self.containers[args[-1]]
            case "inspect" if "{{.Image}}" in args:
                return "sha256:1"
            case "inspect" if "--format" in args:
                nets = {"bridge": {}} if self.online[args[-1]] else {}
                return f"bridge {json.dumps(nets)}"
            case "inspect":
                return json.dumps(
                    [
                        {
                            "Name": f"/{name}",
                            "Config": {"Labels": {f"{place.LABEL}.creature": "alice"}},
                            "State": {"Running": state == "running"},
                            "Created": "2026-12-23T00:00:00Z",
                        }
                        for name, state in self.containers.items()
                    ]
                )
        return ""

    def verbs(self) -> list[str]:
        return [args[0] for args in self.asked]

    def last(self, verb: str) -> tuple[str, ...]:
        return next(args for args in reversed(self.asked) if args[0] == verb)


@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    fake = FakeDocker()
    monkeypatch.setattr(place, "docker", fake)
    monkeypatch.setattr(image, "docker", fake)
    monkeypatch.setattr(limits, "docker", fake)

    async def connect(argv):
        return argv

    monkeypatch.setattr(place.LinuxScreen, "connect", connect)
    return fake


@pytest.mark.parametrize(
    ("kind", "there", "status", "reason"),
    [
        (DockerMissingError("no Docker"), "", NOT_HERE, "docker_missing"),
        (DockerError("daemon off"), "", NOT_HERE, "docker_not_running"),
        ("windows\n", "", NOT_HERE, "docker_windows_containers"),
        ("linux\n", "", CAN_SET_UP, "image_missing"),
        ("linux\n", "this", READY, ""),
        ("linux\n", "older", READY, "image_older"),
    ],
)
async def test_the_state_has_a_reason(fake, kind, there, status, reason):
    fake.kind = kind
    names = {"this": fake.images, "older": [OLDER]}
    fake.images = names.get(there, [])
    state = await DockerPlace().state()
    assert (state.status, state.reason) == (status, reason)
    assert bool(state.detail) == (status == NOT_HERE)


async def test_set_up_tells_its_stage_and_survives_its_caller(fake):
    fake.images = []
    docker_place, stages = DockerPlace(), []
    caller = asyncio.create_task(docker_place.set_up(stages.append))
    await wait_until(lambda: stages)
    state = await docker_place.state()
    assert (state.status, state.detail) == (SETTING_UP, "step 2 of 7")
    assert not state.usable
    caller.cancel()
    await asyncio.gather(caller, return_exceptions=True)
    again = asyncio.create_task(docker_place.set_up(stages.append))
    await asyncio.sleep(0.01)
    fake.build.set()
    await again
    assert fake.verbs().count("build") == 1
    assert stages == ["step 2 of 7", "step 2 of 2"]
    assert (await docker_place.state()).status == READY


async def test_a_failed_build_can_be_tried_again(fake):
    fake.images, fake.build_fails = [], True
    fake.build.set()
    docker_place = DockerPlace()
    with pytest.raises(PlaceUnavailableError, match="no space left"):
        await docker_place.set_up(lambda stage: None)
    assert (await docker_place.state()).status == CAN_SET_UP

    assert (await docker_place.state()).detail.endswith("no space left on device")
    assert fake.verbs().count("build") == 1


async def test_an_older_desktop_works_on_until_and_while_it_is_set_up_again(fake):
    fake.images = [OLDER, f"{image.REPOSITORY}:oldest"]
    docker_place = DockerPlace()
    await docker_place.open(Desk("s1", "alice"))
    assert fake.last("create")[-1] == OLDER
    work = asyncio.create_task(docker_place.set_up(lambda stage: None))
    await wait_until(lambda: "build" in fake.verbs())
    state = await docker_place.state()
    assert (state.status, state.usable) == (SETTING_UP, True)
    fake.build.set()
    await work
    assert await docker_place.state() == PlaceState(READY)
    await docker_place.open(Desk("s1", "bob"))
    assert fake.last("create")[-1] == image.DesktopImage().name


async def test_without_the_reader_the_desktop_is_there_and_can_get_it(fake):
    fake.images, fake.reader_fails = [], True
    fake.build.set()
    docker_place = DockerPlace()
    with pytest.raises(PlaceUnavailableError, match="could not resolve host"):
        await docker_place.set_up(lambda stage: None)
    state = await docker_place.state()
    assert (state.status, state.reason) == (READY, "image_older")
    assert "could not resolve host" in state.detail
    await docker_place.open(Desk("s1", "alice"))
    fake.reader_fails = False
    await docker_place.set_up(lambda stage: None)
    assert await docker_place.state() == PlaceState(READY)


async def test_clearing_deletes_the_desks_and_the_image(fake):
    docker_place = DockerPlace()
    await docker_place.open(Desk("s1", "alice"))
    await docker_place.clear()
    assert fake.containers == {}
    assert (await docker_place.state()).status == CAN_SET_UP


async def test_a_desk_is_created_once_and_started_again(fake, tmp_path):
    docker_place = DockerPlace()
    desk = Desk("s1", "alice", folder=tmp_path)
    argv = await docker_place.open(desk)
    name = docker_place.desk_id(desk)
    assert argv[:2] == ["docker", "exec"] and name in argv
    create = fake.last("create")
    assert f"type=bind,source={tmp_path},target=/work" in create
    assert create[create.index("--network") + 1] == "bridge"
    # beside other containers it gives way, and alone it may use every processor
    shares = ("--cpu-shares", "128")
    assert create[create.index(shares[0]) + 1] == shares[1]
    assert "--cpus" not in create
    # nothing of the desktop is reachable from the network of this computer
    assert not {"-p", "--publish", "-P", "--privileged"} & set(create)
    zone = next(arg for arg in create if arg.startswith("TZ="))
    assert re.fullmatch(r"TZ=<[+-]\d{4}>[+-]\d+:\d\d", zone)

    fake.asked.clear()
    await docker_place.open(desk)
    assert "start" not in fake.verbs()
    await docker_place.stop(desk)
    await docker_place.open(desk)
    assert "create" not in fake.verbs()
    assert fake.last("update")[1:] == (*shares, name)
    # the program is copied before each start, so an update reaches old desktops
    assert fake.verbs().index("cp") < fake.verbs().index("start")


async def test_a_desk_without_folder_and_network_reaches_neither(fake):
    await DockerPlace().open(Desk("s1", "alice", network=False))
    create = fake.last("create")
    assert "--mount" not in create
    assert create[create.index("--network") + 1] == "none"


@pytest.mark.parametrize("folder", ["plain", "a, b", 'say "hi", twice'])
async def test_the_project_folder_is_mounted_whatever_its_name(fake, folder):
    path = Path("projects", folder)
    await DockerPlace().open(Desk("s1", "alice", path))
    create = fake.last("create")
    # Docker reads the value of --mount as one line of CSV
    (fields,) = csv.reader([create[create.index("--mount") + 1]])
    assert fields == ["type=bind", f"source={path}", f"target={place.WORK_FOLDER}"]


async def test_two_connections_at_once_create_one_container(fake):
    docker_place, desk = DockerPlace(), Desk("s1", "alice")
    await asyncio.gather(docker_place.open(desk), docker_place.open(desk))
    assert fake.verbs().count("create") == 1


async def test_only_own_desks_are_removed(fake):
    docker_place, desk = DockerPlace(), Desk("s1", "alice")
    await docker_place.open(desk)
    await docker_place.remove("somebody-elses-container")
    assert "rm" not in fake.verbs()
    assert f"label={place.LABEL}={home_name()}" in fake.last("ps")
    await docker_place.remove(docker_place.desk_id(desk))
    assert fake.containers == {}


def test_every_creature_session_and_home_has_its_own_desk(fake, monkeypatch):
    docker_place = DockerPlace()
    names = {
        docker_place.desk_id(Desk(session, creature))
        for session, creature in (("s1", "a"), ("s1", "b"), ("s2", "a"), ("s1a", ""))
    }
    monkeypatch.setenv("KT_CONFIG_DIR", str(Path.cwd() / "elsewhere"))
    names.add(docker_place.desk_id(Desk("s1", "a")))
    assert len(names) == 5


class TestCommand:
    @pytest.fixture(autouse=True)
    def python_as_docker(self, monkeypatch):
        monkeypatch.setattr(command.shutil, "which", lambda name: sys.executable)

    async def test_output_input_and_messages(self):
        lines = []
        code = "import sys; print(sys.stdin.read()); print('note', file=sys.stderr)"
        out = await docker("-c", code, input=b"abc", on_line=lines.append)
        assert (out.strip(), lines) == ("abc", ["note"])

    async def test_a_failure_carries_the_last_message(self):
        with pytest.raises(DockerError, match="no such image"):
            await docker("-c", "import sys; sys.exit('no such image')")

    async def test_no_answer_in_time_is_a_failure(self):
        with pytest.raises(DockerError, match="no answer within 0.3 s"):
            await docker("-c", "import time; time.sleep(30)", timeout=0.3)

    async def test_no_docker_is_told_apart(self, monkeypatch):
        monkeypatch.setattr(command.shutil, "which", lambda name: None)
        with pytest.raises(DockerMissingError, match="not installed"):
            await docker("info")


async def test_an_older_image_that_cannot_be_deleted_is_told(fake):
    fake.images, fake.images_stay = [OLDER], True
    with pytest.raises(PlaceUnavailableError, match="being used"):
        await DockerPlace().clear()


async def test_a_container_is_held_to_what_the_sandbox_leaves(fake, tmp_path):
    docker_place = DockerPlace()
    tight = FolderLimits(network=False, writes=False, hidden=("keys", ".env"))
    desk = Desk("s1", "alice", folder=tmp_path, limits=tight)
    name = docker_place.desk_id(desk)
    await docker_place.open(desk)
    # offline before it runs, covered once it does
    verbs = fake.verbs()
    assert verbs.index("network") < verbs.index("start") < verbs.index("run")
    assert not fake.online[name]
    assert fake.covered.pop()[-4:] == ("/work", "read", "keys", ".env")
    await docker_place.open(desk)
    assert fake.verbs().count("start") == 1 and not fake.covered

    await docker_place.open(replace(desk, limits=FolderLimits()))
    assert fake.verbs().count("start") == 2
    assert fake.online[name] and not fake.covered

    fake.covers = False
    with pytest.raises((DockerError, PlaceUnavailableError), match="not permitted"):
        await docker_place.open(replace(desk, limits=FolderLimits(reads=False)))
    assert fake.containers[name] == "exited"
