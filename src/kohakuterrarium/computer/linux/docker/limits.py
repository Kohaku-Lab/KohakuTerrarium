"""Hold a started container to what the sandbox leaves of the network and the folder."""

import json

from kohakuterrarium.computer.linux.docker.command import docker
from kohakuterrarium.modules.sandbox.services import FolderLimits

BRIDGE = "bridge"
HELD_S = 60.0
# Runs beside the first process of the container, with rights that nothing in it has:
# the folder, what may be done with it, and the paths in it to cover.
COVER = """set -e
folder=$1 may=$2
shift 2
for path; do
    [ -e "$folder/$path" ] || continue
    if [ -d "$folder/$path" ]; then
        mount -t tmpfs -o ro,size=4k,mode=000 tmpfs "$folder/$path"
    else
        mount --bind /dev/null "$folder/$path"
    fi
done
case $may in
nothing) mount -t tmpfs -o ro,size=4k,mode=000 tmpfs "$folder" ;;
read) mount -o remount,bind,ro "$folder" ;;
esac
"""


async def set_network(name: str, online: bool) -> None:
    """Take the network from a container that was made with one, or give it back."""
    asked = "{{.HostConfig.NetworkMode}} {{json .NetworkSettings.Networks}}"
    said = await docker("inspect", "--format", asked, name)
    made_with, _, networks = said.strip().partition(" ")
    if made_with != BRIDGE:
        return
    now = json.loads(networks or "null") or {}
    if online and not now:
        await docker("network", "connect", BRIDGE, name)
    for network in () if online else now:
        await docker("network", "disconnect", network, name)


async def cover_folder(name: str, folder: str, limits: FolderLimits) -> None:
    """Cover in the running container what may not be read or written in ``folder``."""
    if limits.reads and limits.writes and not limits.hidden:
        return
    may = "nothing" if not limits.reads else "all" if limits.writes else "read"
    image = (await docker("inspect", "--format", "{{.Image}}", name)).strip()
    helper = ["run", "--rm", "--privileged", "--user", "0", "--network", "none"]
    helper += ["--pid", f"container:{name}", "--entrypoint", "nsenter", image]
    helper += ["--target", "1", "--mount", "sh", "-c", COVER, "sh", folder, may]
    await docker(*helper, *limits.hidden, timeout=HELD_S)


__all__ = ["cover_folder", "set_network"]
