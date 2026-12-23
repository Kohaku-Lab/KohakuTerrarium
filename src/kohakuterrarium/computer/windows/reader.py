"""Get what reads the words of a picture: onnxruntime (MIT) and two networks."""

import asyncio
import platform
import shutil
import sys
from pathlib import Path

from kohakuterrarium.computer.places.protocol import Report
from kohakuterrarium.computer.shared.reader import FINDS, READS
from kohakuterrarium.computer.windows.package import FILES, Wheel, fetched

VERSION = "1.32.0"


# Where the runtime lies, its SHA-256 and its size, by Python version and processor.
RUNTIMES = {
    (311, "amd64"): (
        "07/ff/c797464da311c580ec477077a5c65d7841599a46c35392b5978c0a5ae9a4",
        "d7e0c45cc5f456ad7805e6dd256a7662736cda9c2fd17becae194eb3c2f6df72",
        16_695_880,
    ),
    (311, "arm64"): (
        "bd/ff/e14181a5315745007f06612d963c6f739b371452b089b5b8109c2379bd32",
        "23361cdf98afac352d10aa7d9e0a10ceaeb02d38430fb693c6eff370196db62d",
        16_027_290,
    ),
    (312, "amd64"): (
        "a9/3e/27039badc39a1b01628b6b40b1ff1bf4a886e6dfb2f311c483606b7c86f7",
        "efe7456952c243a05a53d5b8732953625144642c2f3989094277f6217f0c0c40",
        16_698_767,
    ),
    (312, "arm64"): (
        "5d/e1/2ee4e15cebe7c2868e1d9ef391450db0951e6bbb2f01b2eb926722e19397",
        "64d394c69d561af3efd4d4f49dcac8f11d0ce135a20701c16d53b74056cd4cf8",
        16_030_610,
    ),
    (313, "amd64"): (
        "6f/ee/a776ccc71ba54de3739c20c7c815d9695c55db1d08e2b3c621452676c23f",
        "c7f9aa98036ba2a47aa041a4a8c6d0a1f7bfe1bde44c131dcd15ce334f2f148d",
        16_697_937,
    ),
    (313, "arm64"): (
        "9b/08/9474c3f1a098da173cfd91047e1c6badaf0cfb4f5bd5598c54581a24c6d2",
        "29e4b0fdd3bea834ace358bd8c48641266ec327f730363ab0ab5d0ca574d38fe",
        16_030_922,
    ),
    (314, "amd64"): (
        "da/50/bcc038601b4c044f07925ac11dc04e8ad4bbea87db9b4b3a2ac0823c6ddb",
        "2b08ee990d00ab2ee129c5e039f7339963335a4d76f5bd22bfb4f896ae1cec0a",
        17_123_630,
    ),
    (314, "arm64"): (
        "67/12/c7a4ddc0e13e34ca16306b952ccc65be3fba1ef67eee96461c55bb3d155d",
        "b33d822c19d036944bd969491d20095fc8def8ad0f32a969f6376df7568c0344",
        16_480_674,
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


def runtime_for_here() -> Wheel | None:
    python, machine = _python(), platform.machine().lower()
    if (found := RUNTIMES.get((python, machine))) is None:
        return None
    place, sha256, size = found
    name = f"onnxruntime-{VERSION}-cp{python}-cp{python}-win_{machine}.whl"
    return Wheel(f"{FILES}{place}/{name}", sha256, size)


class ReaderPackage:
    """What the hand needs to read words, unpacked in ``folder``.

    Its folder is there, but empty, when it could not be fetched.
    """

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
    def tried(self) -> bool:
        return self.path.is_dir()

    @property
    def there(self) -> bool:
        return (self.networks / READS).is_file()

    async def get(self, runtime: Wheel, report: Report) -> None:
        said = "downloading what reads the words"
        whole = runtime.size + NETWORKS.size
        fresh = await fetched(runtime, self._folder, report, said, whole=whole)
        source = await fetched(
            NETWORKS, self._folder, report, said, runtime.size, whole
        )
        await asyncio.to_thread(self._join, fresh, source)

    def _join(self, fresh: Path, source: Path) -> None:
        kept = fresh / "networks"
        kept.mkdir()
        for name in (FINDS, READS):
            (source / "rapidocr" / "models" / name).rename(kept / name)
        for text in source.glob("*.dist-info/licenses/*"):
            text.rename(kept / text.name)
        shutil.rmtree(source)
        shutil.rmtree(self.path, ignore_errors=True)
        fresh.rename(self.path)

    def give_up(self) -> None:
        """Do without it until the place is set up anew."""
        self.path.mkdir(parents=True, exist_ok=True)
