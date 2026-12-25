"""Google's two package lists in small, with the shape of the real ones."""

TERMS = """Terms

1. One line
   and its rest.

2. Two
"""


def _archive(url: str, size: int, sha1: str = "", system: str = "", processor=""):
    system = f"<host-os>{system}</host-os>" if system else ""
    processor = f"<host-arch>{processor}</host-arch>" if processor else ""
    return (
        f"<archive><complete><size>{size}</size><checksum type='sha1'>{sha1}</checksum>"
        f"<url>{url}</url></complete>{system}{processor}</archive>"
    )


def _package(path: str, version: str, channel: int, *archives: str) -> str:
    major, minor = version.split(".")
    return (
        f'<remotePackage path="{path}"><revision><major>{major}</major>'
        f'<minor>{minor}</minor></revision><uses-license ref="sdk-terms"/>'
        f'<channelRef ref="channel-{channel}"/>'
        f"<archives>{''.join(archives)}</archives></remotePackage>"
    )


def _list(*packages: str) -> str:
    return (
        '<l:repo xmlns:l="http://example/repository">'
        f'<license id="sdk-terms" type="text">{TERMS}</license>'
        f"{''.join(packages)}</l:repo>"
    )


def programs(sums: dict[str, str] | None = None) -> str:
    """The list of programs; ``sums`` are the checksums of its Windows files."""
    known = sums or {}
    return _list(
        _package(
            *("emulator", "9.9", 0),
            _archive("emulator-win-9.zip", 90, "", "windows", "x64"),
        ),
        _package(
            *("emulator", "10.1", 0),
            _archive("emulator-linux.zip", 110, "", "linux", "x64"),
            _archive(
                "emulator-win-10.zip", 100, known.get("emulator", ""), "windows", "x64"
            ),
            _archive("emulator-mac-arm.zip", 120, "", "macosx", "aarch64"),
        ),
        _package(
            *("emulator", "11.0", 2),
            _archive("emulator-win-11.zip", 100, "", "windows", "x64"),
        ),
        _package(
            *("platform-tools", "37.0", 0),
            _archive("tools-win.zip", 20, known.get("tools", ""), "windows"),
            _archive("tools-linux.zip", 20, "", "linux"),
            _archive("tools-mac.zip", 20, "", "macosx"),
        ),
    )


def images(sums: dict[str, str] | None = None) -> str:
    known = sums or {}
    prefix = "system-images;android-36;default"
    return _list(
        _package(
            f"{prefix};x86_64",
            "2.0",
            0,
            _archive("x86_64.zip", 300, known.get("image", "")),
        ),
        _package(f"{prefix};arm64-v8a", "2.0", 0, _archive("arm64.zip", 310)),
    )


PROGRAMS, IMAGES = programs(), images()
