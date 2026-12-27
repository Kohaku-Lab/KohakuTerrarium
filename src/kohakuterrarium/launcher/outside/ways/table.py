"""Where else there is what KT downloads: for the start of an address the other starts.

An address of KT itself (``OURS``) is trusted as the first one is. Everybody else is only
asked for what KT knows the checksum of, unless the user chose the mirrors.
"""

from dataclasses import dataclass
from urllib.parse import urlsplit

OURS = "https://terrarium.kohaku-lab.org/get/"

FILES = "https://files.pythonhosted.org/packages/"
INDEX = "https://pypi.org/simple/"
_RELEASES = "https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/"
_MARKET = "https://raw.githubusercontent.com/Kohaku-Lab/TerrariumMarket/main/"
_PYTHON = "https://github.com/astral-sh/python-build-standalone/releases/download/"
_CHROMIUM = "https://cdn.playwright.dev/builds/"
_WHISPER = (
    "https://huggingface.co/ggerganov/whisper.cpp/resolve/"
    "5359861c739e955e79d9a303bcbc70fb988958b1/"
)

# The mirrors of the Python index: their files, and their own index. All keep a file under
# the path it has there, which is made of a checksum.
_MIRRORS = {
    # The first one: it has a file as soon as PyPI has it, the others hours later.
    "huawei": "https://repo.huaweicloud.com/repository/pypi/",
    "aliyun": "https://mirrors.aliyun.com/pypi/",
    "tencent": "https://mirrors.cloud.tencent.com/pypi/",
    # The last one: it refuses some versions of pip.
    "tuna": "https://pypi.tuna.tsinghua.edu.cn/",
}

# By the start of an address. Of several that fit, the longest counts.
WAYS: dict[str, tuple[str, ...]] = {
    FILES: tuple(f"{at}packages/" for at in _MIRRORS.values()),
    # First what PyPI says, checksums included, handed on by KT with the files of a mirror.
    INDEX: (
        *(f"{OURS}pypi/{name}/" for name in _MIRRORS),
        *(f"{at}simple/" for at in _MIRRORS.values()),
    ),
    _PYTHON: ("https://registry.npmmirror.com/-/binary/python-build-standalone/",),
    _CHROMIUM: ("https://cdn.npmmirror.com/binaries/playwright/builds/",),
    _WHISPER: (
        "https://modelscope.cn/models/iceCream2025/whisper.cpp/resolve/master/",
    ),
    f"{_RELEASES}manifests-": (f"{OURS}releases/",),
    f"{_RELEASES}stickers-": (f"{OURS}stickers/",),
    _MARKET: (f"{OURS}market/",),
    "https://models.dev/": (f"{OURS}models/",),
}


@dataclass(frozen=True)
class Source:
    """One kind of download: the start its addresses have, and a file to measure with."""

    name: str
    start: str
    sample: str


# What ``kt doctor`` measures. The files are large enough to tell a speed.
SOURCES = (
    Source(
        "libraries",
        FILES,
        f"{FILES}95/6b/9867b4316ef83931a631470c9a79145a4f1206866085363b012b7bf58c75/"
        "rapidocr-3.10.1-py3-none-any.whl",
    ),
    Source(
        "releases", f"{_RELEASES}manifests-", f"{_RELEASES}manifests-stable/stable.json"
    ),
    Source("market", _MARKET, f"{_MARKET}registry.yaml"),
    Source(
        "python",
        _PYTHON,
        f"{_PYTHON}20261215/cpython-3.13.18%2B20261215-x86_64-unknown-linux-gnu-"
        "install_only_stripped.tar.gz",
    ),
    Source(
        "browser",
        _CHROMIUM,
        f"{_CHROMIUM}cft/161.0.8219.4/linux64/chrome-linux64.zip",
    ),
)


def others_of(url: str) -> list[str]:
    """What may stand in place of the start of ``url``.

    KT's own wheel is at KT's address as soon as it is at PyPI; mirrors get it later.
    """
    start = start_of(url)
    is_own = start == FILES and url.rpartition("/")[2].startswith("kohakuterrarium-")
    return [*WAYS.get(start, ()), *([f"{OURS}wheels/"] if is_own else [])]


def files_of(index: str) -> str:
    """Where the files lie that a Python index of :data:`WAYS` names."""
    indexes = (INDEX, *WAYS[INDEX])
    return dict(zip(indexes, (FILES, *WAYS[FILES], *WAYS[FILES])))[index]


def start_of(url: str) -> str:
    """The entry of :data:`WAYS` that ``url`` belongs to, or ``""``."""
    return max((one for one in WAYS if url.startswith(one)), key=len, default="")


def is_ours(url: str) -> bool:
    return url.startswith(OURS)


def host_of(url: str) -> str:
    return urlsplit(url).hostname or url


__all__ = [
    "FILES",
    "INDEX",
    "OURS",
    "SOURCES",
    "WAYS",
    "Source",
    "files_of",
    "host_of",
    "is_ours",
    "others_of",
    "start_of",
]
