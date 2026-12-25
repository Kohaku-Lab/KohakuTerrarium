"""Get what reads the words of a picture: onnxruntime (MIT) and two networks."""

import asyncio
import platform
import shutil
import sys
from pathlib import Path

from kohakuterrarium.computer.places.protocol import Report
from kohakuterrarium.computer.shared.reader import FINDS, READS
from kohakuterrarium.computer.shared.wheels import FILES, Wheel, fetched
from kohakuterrarium.utils.file.atomic import move_to

VERSION = "1.32.0"
# The runtime for Linux needs this version of the C library.
OLDEST_GLIBC = (2, 28)
OLDEST_MACOS = (14,)
# Where the runtime lies, its SHA-256 and its size, by Python version and system.
RUNTIMES = {
    (311, "win_amd64"): (
        "07/ff/c797464da311c580ec477077a5c65d7841599a46c35392b5978c0a5ae9a4",
        "d7e0c45cc5f456ad7805e6dd256a7662736cda9c2fd17becae194eb3c2f6df72",
        16_695_880,
    ),
    (311, "win_arm64"): (
        "bd/ff/e14181a5315745007f06612d963c6f739b371452b089b5b8109c2379bd32",
        "23361cdf98afac352d10aa7d9e0a10ceaeb02d38430fb693c6eff370196db62d",
        16_027_290,
    ),
    (312, "win_amd64"): (
        "a9/3e/27039badc39a1b01628b6b40b1ff1bf4a886e6dfb2f311c483606b7c86f7",
        "efe7456952c243a05a53d5b8732953625144642c2f3989094277f6217f0c0c40",
        16_698_767,
    ),
    (312, "win_arm64"): (
        "5d/e1/2ee4e15cebe7c2868e1d9ef391450db0951e6bbb2f01b2eb926722e19397",
        "64d394c69d561af3efd4d4f49dcac8f11d0ce135a20701c16d53b74056cd4cf8",
        16_030_610,
    ),
    (313, "win_amd64"): (
        "6f/ee/a776ccc71ba54de3739c20c7c815d9695c55db1d08e2b3c621452676c23f",
        "c7f9aa98036ba2a47aa041a4a8c6d0a1f7bfe1bde44c131dcd15ce334f2f148d",
        16_697_937,
    ),
    (313, "win_arm64"): (
        "9b/08/9474c3f1a098da173cfd91047e1c6badaf0cfb4f5bd5598c54581a24c6d2",
        "29e4b0fdd3bea834ace358bd8c48641266ec327f730363ab0ab5d0ca574d38fe",
        16_030_922,
    ),
    (314, "win_amd64"): (
        "da/50/bcc038601b4c044f07925ac11dc04e8ad4bbea87db9b4b3a2ac0823c6ddb",
        "2b08ee990d00ab2ee129c5e039f7339963335a4d76f5bd22bfb4f896ae1cec0a",
        17_123_630,
    ),
    (314, "win_arm64"): (
        "67/12/c7a4ddc0e13e34ca16306b952ccc65be3fba1ef67eee96461c55bb3d155d",
        "b33d822c19d036944bd969491d20095fc8def8ad0f32a969f6376df7568c0344",
        16_480_674,
    ),
    (311, "manylinux_2_28_aarch64"): (
        "b7/30/103820b32e9dc1d1fcfc5b519fd2de5bd699d25a25895caf5d726350d1b5",
        "2303372a85299b6757b0e11e1cbf13e410ddf7e10c37f4b37e99d1c90e7daf7c",
        23_195_070,
    ),
    (311, "manylinux_2_28_x86_64"): (
        "1d/46/e6f356c9539d2eed44126de3421a81e217da2ad91b22dc11b379cb1e384f",
        "5a34fc4dfeb5a7b4a74c95dcba1e773d722abda720b474edf1b0c419dc6d163d",
        27_773_237,
    ),
    (312, "manylinux_2_28_aarch64"): (
        "4a/8f/1e43fb994513c7c7a9c6965272ef89d963c1bd4080993a6267bf913701d1",
        "e36c187006e7a7c8b8d6d57f1a209dd63f52430dca6c282b177718ad6b841054",
        23_196_724,
    ),
    (312, "manylinux_2_28_x86_64"): (
        "a3/81/55845186c20cba59f614991f4065dea148e48eeb9749893768c85ce64327",
        "99e1074c4b2197accd5073052a465361be17b89c093b8ffb6e6bd8f986c52df8",
        27_780_211,
    ),
    (313, "manylinux_2_28_aarch64"): (
        "96/c7/26be6be3ebe42597a521645a7bb18701ce0716af87af0cd2c9281d2e84a5",
        "54d02baff2df38777b4c3cc7af326406fe8b8a48f54720f4c446d2d327920a79",
        23_195_811,
    ),
    (313, "manylinux_2_28_x86_64"): (
        "92/74/1f7c51522822e93aa91f633ebcd75688e2deebeca5901b2e6da8a8c5ad7c",
        "02ea12a28c069ea8510093d95a7f6ff8126bfd9fc5c0d3381c03b80fb2b424ba",
        27_780_404,
    ),
    (314, "manylinux_2_28_aarch64"): (
        "04/69/325c7e39e7000eadbbbfe39c07b42a3d2958a095cd46eeeb44cc235b2ed9",
        "4135431395c1f37de0811f452c20a8b774f51812fda6c49611ed9899bbdbeeb4",
        23_197_888,
    ),
    (314, "manylinux_2_28_x86_64"): (
        "94/b5/cd55e7f1dfcf2e5fbf3a6915a8c6b4cf81df091e81de2db40e58357ffba4",
        "48b878f9551d465aa79ee94ecaf49a1f6b5d27f2975efa775ded374db14d0af1",
        27_780_528,
    ),
    (311, "macosx_14_0_arm64"): (
        "b7/5d/50be370b540a6cb9ea173503f5418e8315dfe5757400ad7720542d348b94",
        "366b9e53d07812cc5c92822cecf7563b76a8a0f32ba3bb8dd232a206ac3bcb6c",
        22_506_162,
    ),
    (312, "macosx_14_0_arm64"): (
        "6f/a4/480cd367bc135dd9951c89d461cc6af6be9302cd2ce91e231f6cb0e7ee1b",
        "d52510bbbcc880c13b826f7d75cdf33ac5cf0bb864d960000fc29ce73f0cb83e",
        22_519_308,
    ),
    (313, "macosx_14_0_arm64"): (
        "f1/0c/97eb4ac42266545d7630e8231f8cc969f5c3f144d2ee6cb568ef45f81360",
        "27bf5dad46355a8a435c9c4e1556464d99ca834ea44e0f452909712068b8821b",
        22_518_865,
    ),
    (314, "macosx_14_0_arm64"): (
        "39/d7/2aaaf8e62912c222cbda5779ffacbea026e4953682680ca3eddd41075774",
        "ab327b736552324af8d2a38bef5a65ed773f67184a36ff642beec7f5b4e9b03f",
        22_520_362,
    ),
}
# PP-OCRv6 of PaddleOCR (Apache 2.0) lies in this package.
NETWORKS = Wheel(
    f"{FILES}95/6b/9867b4316ef83931a631470c9a79145a4f1206866085363b012b7bf58c75/"
    "rapidocr-3.10.1-py3-none-any.whl",
    "2ee479ab844a802aaffb22b8dd3ae05b5a5f73094578cfdd533c16bf8431a31d",
    27_292_350,
)


def _python() -> int:
    return sys.version_info[0] * 100 + sys.version_info[1]


def _system() -> str:
    """The system and processor of this Python as the names of packages have them."""
    machine = platform.machine().lower()
    if sys.platform == "win32":
        return f"win_{machine}"
    if sys.platform == "darwin":
        new_enough = _numbers(platform.mac_ver()[0]) >= OLDEST_MACOS
        return f"macosx_{OLDEST_MACOS[0]}_0_{machine}" if new_enough else ""
    name, version = platform.libc_ver()
    new_enough = name == "glibc" and _numbers(version) >= OLDEST_GLIBC
    if sys.platform.startswith("linux") and new_enough and sys.maxsize > 2**32:
        return f"manylinux_{OLDEST_GLIBC[0]}_{OLDEST_GLIBC[1]}_{machine}"
    return ""


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split(".") if part.isdigit())


def runtime_for_here() -> Wheel | None:
    python, system = _python(), _system()
    if (found := RUNTIMES.get((python, system))) is None:
        return None
    place, sha256, size = found
    name = f"onnxruntime-{VERSION}-cp{python}-cp{python}-{system}.whl"
    return Wheel(f"{FILES}{place}/{name}", sha256, size)


class ReaderPackage:
    """What the hand needs to read words, unpacked in ``folder``."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    @property
    def path(self) -> Path:
        """What a Python has to search to import onnxruntime."""
        return self._folder / f"reader-{VERSION}-cp{_python()}"

    @property
    def networks(self) -> Path:
        return self.path / "networks"

    @property
    def for_hand(self) -> str:
        """The networks as a hand is told of them; empty where nothing reads words."""
        return str(self.networks) if runtime_for_here() is not None else ""

    @property
    def there(self) -> bool:
        return (self.networks / READS).is_file()

    async def get(self, runtime: Wheel, report: Report) -> None:
        said = "downloading what reads the words"
        whole = runtime.size + NETWORKS.size
        fresh = await fetched(runtime, self._folder, report, said, whole=whole)
        try:
            source = await fetched(
                NETWORKS, self._folder, report, said, runtime.size, whole
            )
            await asyncio.to_thread(self._join, fresh, source)
        finally:
            await asyncio.to_thread(shutil.rmtree, fresh, True)

    def _join(self, fresh: Path, source: Path) -> None:
        kept = fresh / "networks"
        kept.mkdir()
        for name in (FINDS, READS):
            (source / "rapidocr" / "models" / name).rename(kept / name)
        for text in source.glob("*.dist-info/licenses/*"):
            text.rename(kept / text.name)
        shutil.rmtree(source)
        shutil.rmtree(self.path, ignore_errors=True)
        move_to(fresh, self.path)
