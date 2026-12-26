"""A line into a container of this computer, and containers that KT makes for it."""

import json
import secrets
import shutil
from typing import Any

from kohakuterrarium.computer.linux.docker.command import (
    DockerError,
    DockerMissingError,
    docker,
)
from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines.line import START, last_words
from kohakuterrarium.hypha.lines.program import ProgramLine
from kohakuterrarium.hypha.place import CONTAINER, Place

LABEL = "kohakuterrarium.place"
# Debian with Python, pip, Git and compilers; an official image.
IMAGE = "python:3.13-trixie"
WORK_FOLDER = "/work"
PULL_S = 1800.0
_NO_DOCKER = "Docker is not installed on this computer. Get it at https://docker.com"
_DOCKER_OFF = "Docker does not run. Start Docker Desktop, or the docker service"


def _reason(name: str, said: str) -> LineError:
    if "No such container" in said:
        return LineError(f"There is no container {name}", "no_container", name=name)
    if "is not running" in said:
        do = f"docker start {name}"
        return LineError(
            f"The container {name} does not run", "container_off", do=do, name=name
        )
    if "docker daemon" in said or "error during connect" in said:
        return LineError(_DOCKER_OFF, "docker_off")
    return LineError(last_words(said) or f"{name} closed the line", "closed")


async def open_container(place: Place, run: str = START) -> ProgramLine:
    """Start ``run`` in a container; one that KT made is started first."""
    program = shutil.which("docker")
    if program is None:
        raise LineError(_NO_DOCKER, "no_docker")
    name = place.target
    try:
        about = json.loads(await docker("inspect", name))[0]
        ours = LABEL in (about["Config"].get("Labels") or {})
        if ours and not about["State"]["Running"]:
            await docker("start", name)
    except DockerError as error:
        raise _reason(name, str(error)) from error
    return await ProgramLine.start(
        [program, "exec", "--interactive", name, "sh", "-c", run],
        lambda said: _reason(name, said),
    )


async def containers() -> dict[str, Any]:
    """The Linux containers here, and why there are none to show."""
    try:
        rows = await docker(
            "ps", "--all", "--format", "{{.Names}}\t{{.Image}}\t{{.State}}\t{{.Labels}}"
        )
    except DockerMissingError:
        return {"containers": [], "code": "no_docker", "problem": _NO_DOCKER}
    except DockerError as error:
        reason = _reason("", str(error))
        return {"containers": [], "code": reason.code, "problem": str(reason)}
    found = [row.split("\t") for row in rows.splitlines() if row.count("\t") == 3]
    # The desktops of creatures are containers too, but none to work in.
    return {
        "containers": [
            {"name": name, "image": image, "running": state == "running"}
            | {"ours": LABEL in labels}
            for name, image, state, labels in found
            if "kohakuterrarium.desk" not in labels
        ],
        "code": "",
        "problem": "",
    }


async def new_container(image: str = "", say: Any = None) -> Place:
    """Make a container to work in and start it; its files stay until it is removed.

    ``say`` hears what the fetching of the image tells.
    """
    image = image.strip() or IMAGE
    name = f"kt-place-{secrets.token_hex(3)}"
    try:
        try:
            await docker("image", "inspect", "--format", "{{.Id}}", image)
        except DockerMissingError:
            raise
        except DockerError:
            await docker("pull", image, timeout=PULL_S, on_line=say)
        command = ["run", "--detach", "--init", "--name", name]
        command += ["--hostname", name, "--label", f"{LABEL}=1"]
        command += ["--workdir", WORK_FOLDER, "--entrypoint", "sleep"]
        await docker(*command, image, "infinity", timeout=60.0)
    except DockerMissingError as error:
        raise LineError(_NO_DOCKER, "no_docker") from error
    except DockerError as error:
        raise _reason(name, str(error)) from error
    return Place(CONTAINER, name, WORK_FOLDER)


async def remove_container(name: str) -> bool:
    """Remove a container that KT made; False for one that it did not make."""
    try:
        asked = f'{{{{index .Config.Labels "{LABEL}"}}}}'
        if (await docker("inspect", "--format", asked, name)).strip() != "1":
            return False
        await docker("rm", "--force", "--volumes", name, timeout=60.0)
    except DockerError as error:
        raise _reason(name, str(error)) from error
    return True


__all__ = [
    "IMAGE",
    "containers",
    "new_container",
    "open_container",
    "remove_container",
]
