"""A network on which GitHub and PyPI do not answer, or crawl, as in mainland China."""

import hashlib
import io
import json
import random
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from kohakuterrarium.cli.doctor.speeds import speed_lines
from kohakuterrarium.launcher import paths, tree_ops, update_runner
from kohakuterrarium.launcher.downloader import DownloadError, download_to
from kohakuterrarium.launcher.feeds import (
    FeedError,
    current_platform_tag,
    current_py_abi_tag,
    fetch_manifest,
)
from kohakuterrarium.launcher.outside.ways import elsewhere, watch, ways_to
from kohakuterrarium.launcher.outside.ways.table import FILES, INDEX, OURS, WAYS
from kohakuterrarium.launcher.settings import AppSettings
from kohakuterrarium.packages.install import install_package_spec, update_package
from kohakuterrarium.packages.installed.changes import changed_files
from kohakuterrarium.packages.installed.record import read_record
from kohakuterrarium.packages.installed.report import Report
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.studio.catalog.packages.packages import update_and_tell
from kohakuterrarium.studio.identity.downloads import load_downloads, save_downloads
from kohakuterrarium.utils.fetching.errors import FetchError
from kohakuterrarium.utils.fetching.files import continue_file
from kohakuterrarium.utils.outside import index
from tests.helpers.network.company_network import CompanyNetwork
from tests.helpers.packages.git_tree import Tree

GITHUB = {"github.com", "raw.githubusercontent.com"}
OUR_HOST = "terrarium.kohaku-lab.org"
WHEEL = bytes(range(256)) * 1600
WHEEL_SUM = hashlib.sha256(WHEEL).hexdigest()
WHEEL_AT = "95/6b/x/thing-1.0-py3-none-any.whl"
MIRRORS = [way.removeprefix("https://") for way in WAYS[FILES]]
MIRROR_HOSTS = [way.partition("/")[0] for way in MIRRORS]
OLD, NEW = "a" * 40, "b" * 40


def _archive(version: str) -> bytes:
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w") as packed:
        text = f"name: plant-shop\nversion: {version}\n"
        packed.writestr(f"plant-shop-{version}/kohaku.yaml", text)
        packed.writestr(
            f"plant-shop-{version}/creatures/fern/config.yaml", "name: fern"
        )
    return held.getvalue()


def _zipped(members: dict[str, str]) -> bytes:
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w") as packed:
        for name, text in members.items():
            packed.writestr(name, text)
    return held.getvalue()


def _files(folder: Path) -> list[Path]:
    return [one for one in folder.rglob("*") if one.is_file()]


def _market(*commits: str, made: str) -> bytes:
    versions = [
        {"tag": f"v{len(commits) - at}.0.0", "commit": commit}
        for at, commit in enumerate(commits)
    ]
    repo = "https://github.com/someone/plant-shop"
    package = {"name": "plant-shop", "repo": repo, "versions": versions}
    listed = {"schema_version": 1, "generated": made, "packages": [package]}
    return yaml.safe_dump(listed).encode()


def _releases(version: str, made: str) -> bytes:
    release = {"version": version, "build_id": "b", "artifacts": []}
    return json.dumps(
        {"schema": 1, "channel": "stable", "generated_at": made, "releases": [release]}
    ).encode()


@pytest.fixture
def network(tmp_path, monkeypatch):
    ours = f"{OUR_HOST}/get"
    copies = {OLD: _archive("1.0.0"), NEW: _archive("2.0.0")}
    listed = {
        f"https://github.com/someone/plant-shop@{commit}": {
            "file": f"plant-shop/{commit}.zip",
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        for commit, data in copies.items()
    }
    sites = {
        f"{FILES.removeprefix('https://')}{WHEEL_AT}": WHEEL,
        **{f"{mirror}{WHEEL_AT}": WHEEL for mirror in MIRRORS},
        f"{ours}/releases/stable/stable.json": _releases("3.0.0", "2026-12-26"),
        f"{ours}/market/registry.yaml": _market(OLD, made="2026-12-26"),
        f"{ours}/packages/copies.json": json.dumps({"copies": listed}).encode(),
        **{f"{ours}/packages/plant-shop/{c}.zip": data for c, data in copies.items()},
        "github.com/x": b"",
        "raw.githubusercontent.com/x": b"",
        **{f"{way.removeprefix('https://')}pip/": b"" for way in WAYS[INDEX]},
        "pypi.org/simple/pip/": b"",
        "mirror.example/files/" + WHEEL_AT: WHEEL,
    }
    made = CompanyNetwork(tmp_path, sites)
    for name in ("HTTP_PROXY", "ALL_PROXY", "NO_PROXY", "KT_MARKETPLACE_SOURCES"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    monkeypatch.setenv("HTTPS_PROXY", f"http://{made.address}")
    monkeypatch.setenv("SSL_CERT_FILE", str(made.authority))
    marketplace.invalidate_cache()
    yield made
    marketplace.invalidate_cache()
    made.end()


async def test_a_file_comes_by_another_way_and_never_a_changed_one(
    network, tmp_path, monkeypatch
):
    """Someone behind the wall waits hours for a wheel, or gets one that was tampered
    with."""
    url, target = FILES + WHEEL_AT, tmp_path / "thing.whl"

    async def fetched() -> list[str]:
        network.asked.clear()
        target.unlink(missing_ok=True)
        await continue_file(url, target, WHEEL_SUM)
        assert target.read_bytes() == WHEEL
        return network.asked

    # a good network notices nothing of the mirrors
    assert await fetched() == ["files.pythonhosted.org"]
    assert elsewhere(url) == "" and load_downloads()["now"] == {}

    # it crawls: a faster way brings the rest, and is the first one from then on
    network.crawls = {"files.pythonhosted.org": 40_000}
    with monkeypatch.context() as sooner:
        sooner.setattr(watch, "LOOK_AFTER_S", 0.05)
        assert (await fetched())[0] == "files.pythonhosted.org"
    good = elsewhere(url)
    assert good in MIRROR_HOSTS and load_downloads()["now"] == {"libraries": good}
    assert await fetched() == [good]

    # it does not answer, and the first mirrors give another file: neither is taken
    network.crawls, network.closed = {}, {"files.pythonhosted.org"}
    changed = {f"{mirror}{WHEEL_AT}" for mirror in MIRRORS[:-1]}
    if good == MIRROR_HOSTS[-1]:
        changed = {f"{mirror}{WHEEL_AT}" for mirror in MIRRORS[1:]}
    network.sites |= dict.fromkeys(changed, b"!" * len(WHEEL))
    await fetched()
    assert not any(host.startswith(elsewhere(url)) for host in changed)
    download_to(url, target, WHEEL_SUM)
    assert target.read_bytes() == WHEEL

    # only changed ones are left: nothing is, and nothing stays behind
    network.sites |= dict.fromkeys((f"{m}{WHEEL_AT}" for m in MIRRORS), b"!" * 9)
    target.unlink()
    with pytest.raises(FetchError):
        await continue_file(url, target, WHEEL_SUM)
    with pytest.raises(DownloadError):
        download_to(url, target, WHEEL_SUM)
    assert not target.exists()

    # what the user says counts more than what KT found
    save_downloads({"kind": "official"})
    network.closed = set()
    assert await fetched() == ["files.pythonhosted.org"]
    save_downloads({"kind": "china", "own": [f"{FILES}=https://mirror.example/files/"]})
    assert await fetched() == ["mirror.example"]


async def test_a_busy_computer_is_not_taken_for_a_slow_network(
    network, tmp_path, monkeypatch
):
    """Each piece takes the computer a minute, and KT leaves the official address."""
    spent = 0.0

    def works(*_progress) -> None:
        nonlocal spent
        spent += 60.0

    clock = SimpleNamespace(monotonic=lambda: time.monotonic() + spent)
    monkeypatch.setattr(watch, "time", clock)
    url, target = FILES + WHEEL_AT, tmp_path / "thing.whl"
    await continue_file(url, target, WHEEL_SUM, works)
    download_to(url, target, WHEEL_SUM, progress=works, chunk_size=4096)
    assert spent > 600
    assert set(network.asked) == {"files.pythonhosted.org"}


def test_releases_and_packages_without_github(network):
    """A KT that cannot reach GitHub gets no version and no package, or an older one
    than it has."""
    network.closed = set(GITHUB)
    settings = AppSettings(channel="stable")
    assert fetch_manifest(settings)["releases"][0]["version"] == "3.0.0"

    assert install_package_spec("@plant-shop", deps="never") == "plant-shop"
    root = get_package_root("plant-shop")
    assert (root / "creatures/fern/config.yaml").is_file()
    assert read_record(root)["version"] == "v1.0.0"

    # it updates by the same way
    listed = f"{OUR_HOST}/get/market/registry.yaml"
    network.sites[listed] = _market(NEW, OLD, made="2026-12-27")
    marketplace.fetch_marketplace_sync(force=True)
    update_package("plant-shop", deps="never")
    assert read_record(get_package_root("plant-shop"))["version"] == "v2.0.0"

    # a list of ours that lags behind what is known here takes nothing back
    network.sites[listed] = _market(OLD, made="2026-12-26")
    marketplace.fetch_marketplace_sync(force=True)
    assert marketplace.resolve_sync("@plant-shop")[1].tag == "v2.0.0"
    at = f"{OUR_HOST}/get/releases/stable/stable.json"
    network.sites[at] = _releases("2.9.0", "2026-12-01")
    fresh = fetch_manifest(settings, force_refresh=True)
    assert fresh["releases"][0]["version"] == "3.0.0"

    # a copy that is not what the list says is not installed
    network.sites[f"{OUR_HOST}/get/packages/plant-shop/{OLD}.zip"] = _archive("6.6.6")
    with pytest.raises(RuntimeError, match="github.com"):
        install_package_spec("@plant-shop@v1.0.0", deps="never")
    assert read_record(get_package_root("plant-shop"))["version"] == "v2.0.0"

    # KT's own address is gone too: the first one is what the user is told about
    network.closed |= {OUR_HOST}
    with pytest.raises(RuntimeError, match="github.com"):
        install_package_spec("@plant-shop@v1.0.0", deps="never")


def test_a_git_that_is_ended_is_in_nobodys_way(network, tmp_path, monkeypatch):
    """GitHub crawls and the copy at hand is not installed, or a mirror that stalls takes
    GitHub along: what an ended git left, or still writes, is where the next one goes.
    """
    shop = Tree(tmp_path / "plant-shop")
    shop.commit(
        **{"kohaku.yaml": "name: plant-shop\n", "seeds.bin": random.randbytes(99_999)}
    )
    shop.git("tag", "v1.0.0")
    shop.git("repack", "-adq")
    shop.git("update-server-info")
    files = shop.root / ".git"
    served = {f.relative_to(files).as_posix(): f.read_bytes() for f in _files(files)}
    for host in ("github.com", "mirror.example"):
        at = f"{host}/someone/plant-shop"
        network.sites |= {f"{at}/{name}": data for name, data in served.items()}
    network.sites[f"{OUR_HOST}/get/market/registry.yaml"] = _market(
        "v1.0.0", made="2026-12-26"
    )
    copies = f"{OUR_HOST}/get/packages/copies.json"
    listed = json.loads(network.sites[copies])["copies"]
    listed["https://github.com/someone/plant-shop@v1.0.0"] = [*listed.values()][0]
    network.sites[copies] = json.dumps({"copies": listed}).encode()

    wait = subprocess.Popen.wait

    def until_it_writes(process, timeout=None):
        """The seconds that KT looks on are over in the middle of the largest file."""
        while timeout and process.poll() is None:
            if any(one.endswith(".pack") for one in network.under_way):
                for host in stalls:
                    network.closed.add(host)
                if process.pid not in looked_after:
                    looked_after.add(process.pid)
                    raise subprocess.TimeoutExpired(process.args, timeout)
                break
            time.sleep(0.01)
        return wait(process, timeout)

    looked_after: set[int] = set()
    monkeypatch.setattr(subprocess.Popen, "wait", until_it_writes)

    # GitHub crawls: the copy comes in place of what git was writing
    stalls: set[str] = set()
    network.crawls = {"github.com": 20_000}
    assert install_package_spec("@plant-shop", deps="never") == "plant-shop"
    root = get_package_root("plant-shop")
    assert looked_after and not (root / ".git").exists()
    assert (root / "creatures/fern/config.yaml").is_file()

    # the user's mirror stalls: GitHub itself is asked, and git goes on there
    looked_after.clear()
    stalls, network.crawls = {"mirror.example"}, {"mirror.example": 20_000}
    own = {"https://github.com/": "https://mirror.example/"}
    save_downloads({"kind": "official", "own": own})
    install_package_spec("@plant-shop@v1.0.0", deps="never")
    root = get_package_root("plant-shop")
    assert looked_after and (root / ".git").exists() and (root / "seeds.bin").exists()
    assert [one.name for one in root.parent.iterdir()] == ["plant-shop"]


def test_a_release_without_github_is_made_of_its_wheels(network):
    """An update that waits for GitHub for ever, or that takes a changed library."""
    network.closed = GITHUB | {"files.pythonhosted.org"}

    def offer(version: str, *, changed: bool = False, library: str = "lib/a.py"):
        own = {"kohakuterrarium/__init__.py": f'__version__ = "{version}"\n'}
        scripts, headers = "lib-1.data/scripts/lib", "lib-1.data/headers/h"
        found = {
            f"kohakuterrarium-{version}-py3-none-any.whl": _zipped(own),
            "lib-1-py3-none-any.whl": _zipped(
                {library: "a", scripts: "b", headers: "c"}
            ),
        }
        wheels = []
        for name, body in found.items():
            digest = hashlib.sha256(body).hexdigest()
            wheels.append({"url": FILES + name, "sha256": digest, "size": len(body)})
            sent = b"another file" if changed else body
            network.sites |= {f"{mirror}{name}": sent for mirror in MIRRORS}
        artifact = {
            "platform": current_platform_tag(),
            "py_abi": current_py_abi_tag(),
            "url": f"https://github.com/kt/{version}.tar.gz",
            "sha256": "0" * 64,
            "wheels": wheels,
            "about": {"version": version, "build_id": "b", "session_format": 4},
        }
        release = {"version": version, "build_id": "b", "artifacts": [artifact]}
        listed = json.loads(_releases(version, "2026-12-27")) | {"releases": [release]}
        at = f"{OUR_HOST}/get/releases/stable/stable.json"
        network.sites[at] = json.dumps(listed).encode()

    offer("3.0.0")
    assert update_runner.first_install().version == "3.0.0"
    tree = paths.version_dir("3.0.0")
    site = paths.site_packages_dir(tree)
    assert tree_ops.session_format("3.0.0") == 4
    assert (site / "lib/a.py").read_text() == "a"
    assert (site / "bin/lib").read_text() == "b"
    assert not list(tree.rglob("h"))
    assert not list((paths.runtime_dir() / "downloads").iterdir())
    # no mirror has KT's own wheel yet: it was published a minute ago
    offer("3.0.1")
    own = "kohakuterrarium-3.0.1-py3-none-any.whl"
    wheel = [network.sites.pop(f"{mirror}{own}") for mirror in MIRRORS][0]
    network.sites[f"{OUR_HOST}/get/wheels/{own}"] = wheel
    assert update_runner.run_update().version == "3.0.1"

    # a mirror that gives other files, and a wheel that writes beside the release
    for version, bad in (
        ("3.0.2", {"changed": True}),
        ("3.0.3", {"library": "../../../outside.py"}),
    ):
        offer(version, **bad)
        assert not update_runner.run_update().ok
        assert tree_ops.read_active_pointer().version == "3.0.1"
        assert not paths.version_dir(version).exists()
    assert not list(paths.config_home().rglob("outside.py"))


def test_a_package_goes_from_git_to_a_copy_and_back(network, tmp_path):
    """What the user changed is put aside at the first update from a copy, because git
    on Windows ends lines in another way; or a copy is never the newest."""
    shop, config = Tree(tmp_path / "plant-shop"), "creatures/fern/config.yaml"
    commits, copies = [], {}
    for number in "123":
        shop.write("kohaku.yaml", f"name: plant-shop\nversion: {number}.0.0\n")
        shop.write("guide.md", f"guide {number}\n")
        shop.commit(**{config: "name: fern\nmodel: small\n"})
        commits.insert(0, shop.git("rev-parse", "HEAD"))
        packed = tmp_path / f"{number}.zip"
        shop.git("archive", "--prefix=plant-shop/", "-o", str(packed), "HEAD")
        file, data = f"plant-shop/{commits[0]}.zip", packed.read_bytes()
        network.sites[f"{OUR_HOST}/get/packages/{file}"] = data
        copies[f"https://github.com/someone/plant-shop@{commits[0]}"] = {
            "file": file,
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    listed = f"{OUR_HOST}/get/packages/copies.json"
    network.sites[listed] = json.dumps({"copies": copies}).encode()
    network.closed = set(GITHUB)
    git_config = Path.home() / ".gitconfig"

    def offered(newest: int, by_git: bool) -> None:
        there = f'[url "{shop.root.as_uri()}"]\n\tinsteadOf = {repo}\n'
        git_config.write_text(
            "[core]\n\tautocrlf = true\n" + (there if by_git else ""), "utf-8"
        )
        network.sites[f"{OUR_HOST}/get/market/registry.yaml"] = _market(
            *commits[3 - newest :], made=f"2026-12-2{newest}"
        )
        save_downloads({"kind": "automatic"})
        marketplace.fetch_marketplace_sync(force=True)
        save_downloads({"kind": "official" if by_git else "automatic"})

    def stands(guide: int, by_git: bool) -> None:
        assert (root / "guide.md").read_text("utf-8") == f"guide {guide}\n"
        assert (root / ".git").exists() is by_git
        assert (root / config).read_text("utf-8") == "name: fern\nmodel: large\n"
        assert set(changed_files(root)) == {config, "notes.md"}
        assert not (root.parent.parent / "package-changes").exists()

    repo = "https://github.com/someone/plant-shop"
    offered(1, by_git=True)
    install_package_spec("@plant-shop", deps="never")
    root = get_package_root("plant-shop")
    assert b"\r\n" in (root / config).read_bytes()
    (root / config).write_bytes(b"name: fern\r\nmodel: large\r\n")
    (root / "notes.md").write_text("mine\n", "utf-8")
    stands(1, by_git=True)

    offered(2, by_git=False)
    assert update_and_tell("plant-shop")[1] == "Updated: plant-shop"
    stands(2, by_git=False)
    assert update_and_tell("plant-shop")[1].startswith("Already the newest")

    offered(3, by_git=True)
    assert update_and_tell("plant-shop")[1] == "Updated: plant-shop"
    stands(3, by_git=True)

    offered(3, by_git=False)
    for older in ("@plant-shop@v1.0.0", f"{repo}@{commits[2]}"):
        install_package_spec(older, deps="never", report=(report := Report()))
        stands(1, by_git=False)
        assert len(report.notes) == 1
        assert "pinned version" in update_and_tell("plant-shop")[1]


def test_our_domain_gone_harms_nobody_who_reaches_github(network):
    network.closed = {OUR_HOST, *MIRROR_HOSTS}
    at = "github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable"
    network.sites[f"{at}/stable.json"] = _releases("3.0.1", "2026-12-27")
    settings = AppSettings(channel="stable")
    assert fetch_manifest(settings)["releases"][0]["version"] == "3.0.1"
    assert set(network.asked) == {"github.com"}
    network.closed = {OUR_HOST, "github.com"}
    with pytest.raises(FeedError, match="github.com"):
        fetch_manifest(settings, force_refresh=True)


_PIP = """
import json, os, sys
index = os.environ.get("PIP_INDEX_URL") or os.environ.get("UV_DEFAULT_INDEX", "")
with open(sys.argv[1], "a") as told:
    told.write(index + "\\n")
if "/huawei/" in index and index != sys.argv[2]:
    sys.exit("ERROR: THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE.")
if index and index != sys.argv[2]:
    sys.exit("ERROR: HTTP error 403 while getting https://m.example/x.whl")
if index != sys.argv[2]:
    sys.exit("NewConnectionError: failed to establish a new connection")
"""


def test_pip_and_uv_ask_the_index_that_is_good_or_the_users(
    network, tmp_path, monkeypatch
):
    """One of the two asks PyPI although the user set a mirror for the other."""
    told = tmp_path / "told.txt"

    def asked(good: str, **given) -> list[str]:
        told.write_text("")
        index.run_installer([sys.executable, "-c", _PIP, str(told), good], **given)
        return told.read_text().splitlines()

    first, second = WAYS[INDEX][:2]
    assert asked("") == [""]
    assert asked(second) == ["", first, second]
    assert asked(second, uv=True) == [second]
    # the index of a mirror vouches for its own files: only who chose it is led there
    for kind, everybody in (("automatic", False), ("china", True)):
        monkeypatch.setenv("KT_DOWNLOAD_SOURCES", kind)
        with pytest.raises(subprocess.CalledProcessError, match="1"):
            asked("nobody")
        led = {one for one in told.read_text().split() if not one.startswith(OURS)}
        assert bool(led) is everybody

    own = "https://mirror.example/simple"
    monkeypatch.setenv("UV_DEFAULT_INDEX", own)
    monkeypatch.setenv("KT_DOWNLOAD_SOURCES", "china")
    assert asked(own) == [own]
    monkeypatch.delenv("UV_DEFAULT_INDEX")
    monkeypatch.setenv("PIP_INDEX_URL", own)
    assert asked(own, uv=True) == [own]


def test_a_list_without_a_checksum_comes_only_from_us():
    for start, others in WAYS.items():
        ways = ways_to(f"{start}a", checked=False)
        assert [way for way in ways[1:] if not way.startswith(OURS)] == [], others


def test_the_doctor_says_what_is_slow_and_what_is_faster(network):
    network.closed = GITHUB | {"files.pythonhosted.org"}
    lines = speed_lines()
    assert any(MIRROR_HOSTS[0] in line for line in lines)
    assert any("files.pythonhosted.org" in line for line in lines)
