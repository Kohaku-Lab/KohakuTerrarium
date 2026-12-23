"""Google's list of SDK packages: which files this computer needs, and their licence."""

import hashlib
import platform
import re
import sys
import xml.etree.ElementTree as ElementTree
from collections.abc import Iterable
from dataclasses import dataclass

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.places.protocol import Licence

SOURCE = "https://dl.google.com/android/repository/"
PROGRAMS_LIST = f"{SOURCE}repository2-3.xml"
IMAGES = f"{SOURCE}sys-img/android/"
IMAGES_LIST = f"{IMAGES}sys-img2-3.xml"
STABLE = "channel-0"
ANDROID = "android-36"

_SYSTEMS = {"win32": "windows", "linux": "linux", "darwin": "macosx"}
_PROCESSORS = {
    "amd64": "x64",
    "x86_64": "x64",
    "arm64": "aarch64",
    "aarch64": "aarch64",
}
_IMAGE_KINDS = {"x64": "x86_64", "aarch64": "arm64-v8a"}
# Computers that Google makes a stable emulator for.
_SUPPORTED = {
    ("windows", "x64"),
    ("linux", "x64"),
    ("macosx", "x64"),
    ("macosx", "aarch64"),
}


@dataclass(frozen=True)
class Host:
    """The kind of this computer, in the words of Google's list."""

    system: str
    processor: str

    @property
    def supported(self) -> bool:
        return (self.system, self.processor) in _SUPPORTED

    @property
    def image_kind(self) -> str:
        return _IMAGE_KINDS.get(self.processor, "")

    @property
    def image_folder(self) -> str:
        """Where the Android system lies inside an SDK."""
        return f"system-images/{ANDROID}/default/{self.image_kind}"


def this_host() -> Host:
    processor = platform.machine().lower()
    return Host(
        _SYSTEMS.get(sys.platform, sys.platform), _PROCESSORS.get(processor, processor)
    )


@dataclass(frozen=True)
class SdkFile:
    """One archive to get; it is unpacked into ``folder`` of the SDK."""

    name: str
    url: str
    size: int
    sha1: str
    licence: str
    folder: str = ""


@dataclass(frozen=True)
class Needed:
    """Everything to fetch for one computer, and the terms it comes under."""

    files: tuple[SdkFile, ...]
    licences: tuple[Licence, ...]

    @property
    def size(self) -> int:
        return sum(file.size for file in self.files)


def needed(programs: str, images: str, host: Host) -> Needed:
    """Read both of Google's lists; raises when a part is not in them."""
    lists = [ElementTree.fromstring(text) for text in (programs, images)]
    image = f"system-images;{ANDROID};default;{host.image_kind}"
    files = (
        _newest(lists[0], "emulator", host, SOURCE),
        _newest(lists[0], "platform-tools", host, SOURCE),
        _newest(lists[1], image, host, IMAGES, host.image_folder.rpartition("/")[0]),
    )
    terms = {
        node.get("id", ""): _licence(node.get("id", ""), node.text or "")
        for root in lists
        for node in root.iter("license")
    }
    wanted = dict.fromkeys(file.licence for file in files)
    if missing := [name for name in wanted if name not in terms]:
        raise PlaceUnavailableError(f"Google's list lacks the licence {missing[0]}")
    return Needed(files, tuple(terms[name] for name in wanted))


def _licence(name: str, text: str) -> Licence:
    """With the fingerprint Google's own tools write down for an acceptance."""
    plain = re.sub(r"(?<=\s)[ \t]*", "", text)
    plain = re.sub(r"(?<!\n)\n(?!\n)", " ", plain).strip()
    return Licence(name, text.strip(), hashlib.sha1(plain.encode("utf-8")).hexdigest())


def _newest(
    root: ElementTree.Element, path: str, host: Host, source: str, folder: str = ""
) -> SdkFile:
    found = [
        (_version(package), archive, package)
        for package in root.iter("remotePackage")
        if package.get("path") == path
        and package.find("channelRef").get("ref") == STABLE
        for archive in _fitting(package.iter("archive"), host)
    ]
    if not found:
        raise PlaceUnavailableError(f"Google offers no {path} for this computer")
    _, archive, package = max(found, key=lambda one: one[0])
    return SdkFile(
        name=path.partition(";")[0],
        url=source + archive.findtext("complete/url", ""),
        size=int(archive.findtext("complete/size", "0")),
        sha1=archive.findtext("complete/checksum", ""),
        licence=package.find("uses-license").get("ref"),
        folder=folder,
    )


def _fitting(archives: Iterable[ElementTree.Element], host: Host):
    for archive in archives:
        system, processor = archive.findtext("host-os"), archive.findtext("host-arch")
        if system in (None, host.system) and processor in (None, host.processor):
            yield archive


def _version(package: ElementTree.Element) -> tuple[int, ...]:
    return tuple(int(part.text or 0) for part in package.find("revision"))
