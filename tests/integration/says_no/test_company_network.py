"""KT in the network of a company: a proxy with a sign-in and its own certificates."""

import hashlib
import json
import subprocess
from importlib.util import find_spec

import pytest
import yaml

from kohakuterrarium.cli.doctor.way_out import out_of_reach, places
from kohakuterrarium.errors import PackageError
from kohakuterrarium.launcher import settings
from kohakuterrarium.launcher.feeds import FeedError, fetch_manifest
from kohakuterrarium.launcher.settings import AppSettings, FeedConfig
from kohakuterrarium.llm.discovery.discovery import ModelDiscoveryError, discover_models
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.recovery.refusal import refusal_of
from kohakuterrarium.packages import git_backend, manifest
from kohakuterrarium.packages.git_backend import clone_repo
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.packages.marketplace.types import MarketplaceError
from kohakuterrarium.utils.fetching.errors import FetchError
from kohakuterrarium.utils.fetching.files import continue_file
from kohakuterrarium.utils.outside import index
from kohakuterrarium.utils.outside.clients import async_client
from kohakuterrarium.utils.refusal import told_apart
from tests.helpers.network.company_network import CompanyNetwork

ARCHIVE = b"a browser" * 1000
BLOCKED = b"""<html><head><title>Web Page
 Blocked &amp; logged</title></head><body>Against company policy. User: ann</body>"""
OF_THE_SITE = """<title>Just a moment</title>café, not a robot? At an office you can ask
the network administrator to run a scan."""
SITES = {
    "market.example/registry.yaml": yaml.safe_dump(
        {
            "schema_version": 1,
            "packages": [
                {
                    "name": "tools-of-ours",
                    "repo": "https://git.example/tools",
                    "versions": [{"tag": "v1.0.0"}],
                }
            ],
        }
    ).encode(),
    "files.example/browser.zip": ARCHIVE,
    "feed.example/stable.json": json.dumps({"schema": 1, "releases": []}).encode(),
    "openrouter.ai/api/v1/models": json.dumps({"data": [{"id": "a/b"}]}).encode(),
    "git.example/tools": b"",
    "api.example/v1": b"",
    "pypi.org/simple/pip/": b"",
}


@pytest.fixture
def network(tmp_path, monkeypatch):
    made = CompanyNetwork(tmp_path, SITES, login="ann:p@ss")
    for name in ("HTTP_PROXY", "ALL_PROXY", "NO_PROXY", "SSL_CERT_FILE"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    monkeypatch.setenv("KT_MARKETPLACE_SOURCES", "https://market.example/registry.yaml")
    yield made
    made.end()


@pytest.mark.real_llm_provider
async def test_every_way_out_takes_the_proxy_and_says_what_it_lacks(
    network, monkeypatch, tmp_path
):
    """Each part of KT goes out by itself, and one that forgets the proxy, a certificate
    or the reason leaves the person in such a network without a clue."""
    archive, digest = tmp_path / "browser.zip", hashlib.sha256(ARCHIVE).hexdigest()

    async def market():
        marketplace.invalidate_cache()
        return [one.name for one in await marketplace.fetch_marketplace(force=True)]

    async def file():
        await continue_file("https://files.example/browser.zip", archive, digest)
        return archive.read_bytes() == ARCHIVE

    async def feed():
        own = FeedConfig(kind="custom", url="https://feed.example")
        return fetch_manifest(AppSettings(feed=own))["schema"]

    async def models():
        return [one.id for one in await discover_models("openrouter")]

    async def git(into="tools"):
        clone_repo("https://git.example/tools", tmp_path / into)

    async def chat():
        provider = OpenAIProvider(
            api_key="k", model="m", base_url="https://api.example/v1", max_retries=0
        )
        try:
            async for _ in provider.chat([{"role": "user", "content": "hi"}]):
                pass
        except Exception as error:
            raise RuntimeError(refusal_of(error, provider).plain()) from error
        finally:
            await provider.close()

    hosts = {site.partition("/")[0] for site in SITES}

    async def told_by_each() -> dict[str, tuple[str, str]]:
        found = {}
        for ask in (market, file, feed, models, git, chat):
            with pytest.raises(
                (MarketplaceError, FetchError, FeedError, ModelDiscoveryError)
                + (RuntimeError,)
            ) as error:
                await ask()
            told = told_apart(str(error.value)) or pytest.fail(
                f"{ask.__name__}: {error.value}\nasked: {network.asked}\n"
                f"broke off: {network.broke}"
            )
            refusal, _ = told
            found[ask.__name__] = refusal.kind
            assert any(host in str(error.value) for host in (network.address, *hosts))
            assert "p@ss" not in str(error.value) and "p%40ss" not in str(error.value)
        return found

    async def told_after_silence() -> str:
        """What KT makes of the words of git on Ubuntu 22.04, the same for each reason."""
        silent = (
            b"fatal: unable to access 'https://git.example/': Empty reply from server"
        )

        def of_ubuntu(command, *_, **__):
            raise subprocess.CalledProcessError(128, command, stderr=silent)

        with monkeypatch.context() as patched, pytest.raises(RuntimeError) as error:
            patched.setattr(git_backend, "run_outside", of_ubuntu)
            await git()
        return told_apart(str(error.value))[0].kind

    async def told_when_it_takes_long() -> str:
        """The same of a git that says nothing for longer than KT waits."""
        wait, waited = subprocess.Popen.wait, set()

        def not_yet(process, timeout=None):
            if timeout and process.pid not in waited:
                waited.add(process.pid)
                raise subprocess.TimeoutExpired(process.args, timeout)
            return wait(process, timeout)

        with monkeypatch.context() as patched, pytest.raises(RuntimeError) as error:
            patched.setattr(subprocess.Popen, "wait", not_yet)
            await git(into=f"tools-{len(network.asked)}")
        return told_apart(str(error.value))[0].kind

    every = ("market", "file", "feed", "models", "git", "chat")

    # no name and password: each asks once and says what the proxy wants
    monkeypatch.setenv("HTTPS_PROXY", network.address)
    assert await told_by_each() == dict.fromkeys(every, "proxy_sign_in")
    assert network.asked.count("files.example") == 1
    assert await told_when_it_takes_long() == "proxy_sign_in"

    # signed in, but the certificates of the company are not known here
    monkeypatch.setenv("HTTPS_PROXY", f"http://ann:p%40ss@{network.address}")
    assert await told_by_each() == dict.fromkeys(every, "untrusted")
    assert await told_after_silence() == "untrusted"
    assert await told_when_it_takes_long() == "untrusted"

    # the company lets nobody to these sites
    monkeypatch.setenv("SSL_CERT_FILE", str(network.authority))
    network.closed = hosts
    assert await told_by_each() == dict.fromkeys(every, "proxy")
    assert await told_after_silence() == "proxy"

    # or it shows a page of its own in place of them
    network.closed, network.shown = set(), dict.fromkeys(hosts, BLOCKED)
    assert await told_by_each() == dict.fromkeys(every, "not_allowed")
    with pytest.raises(FeedError, match="Web Page Blocked & logged"):
        await feed()

    # a site that refuses by itself is not taken for the network, and its page is whole
    network.shown = {"files.example": OF_THE_SITE.encode()}
    async with async_client() as client:
        answer = await client.get("https://files.example/browser.zip")
    assert (answer.status_code, answer.text) == (403, OF_THE_SITE)

    # a file of certificates that is none is named, not the certificate of the company
    network.shown = {}
    for name in ("nowhere.pem", "browser.zip"):
        archive.write_bytes(b"no certificate")
        monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / name))
        with pytest.raises(FeedError, match=name):
            await feed()
    archive.unlink()

    # all is set: the same calls work, without a restart
    monkeypatch.setenv("SSL_CERT_FILE", str(network.authority))
    assert await market() == ["tools-of-ours"]
    assert await file()
    assert await feed() == 1
    assert await models() == ["a/b"]


@pytest.mark.parametrize(
    "said, shown, kind",
    [
        (
            b"broken by 'OSError('Tunnel connection failed: 407 Proxy",
            {},
            "proxy_sign_in",
        ),
        (
            b"ERROR: Could not find x (from versions: none)",
            {"pypi.org": BLOCKED},
            "not_allowed",
        ),
        (
            b"ERROR: HTTP error 403 while getting https://files.example/x.whl",
            {"files.example": BLOCKED},
            "not_allowed",
        ),
        (b"ERROR: Could not find x (from versions: none)", {}, None),
    ],
)
def test_a_library_that_did_not_come_says_what_stood_in_the_way(
    network, monkeypatch, tmp_path, said, shown, kind
):
    """pip does not say that a page of the network came in place of its index."""
    login = "" if kind == "proxy_sign_in" else "ann:p%40ss@"
    monkeypatch.setenv("HTTPS_PROXY", f"http://{login}{network.address}")
    monkeypatch.setenv("SSL_CERT_FILE", str(network.authority))
    network.shown = shown

    def pip(command, *_, **__):
        raise subprocess.CalledProcessError(1, command, stderr=said)

    monkeypatch.setattr(index, "run_outside", pip)
    (tmp_path / "kohaku.yaml").write_text("python_dependencies: [x]", "utf-8")
    with pytest.raises(PackageError) as error:
        manifest._install_python_deps(tmp_path)
    found = told_apart(str(error.value))
    assert (found[0].kind if found else None) == kind


def test_the_doctor_asks_the_mirrors_of_a_network_and_not_what_they_replace(
    network, monkeypatch
):
    monkeypatch.setenv("HTTPS_PROXY", f"http://ann:p%40ss@{network.address}")
    monkeypatch.setenv("SSL_CERT_FILE", str(network.authority))
    mirror = "PIP_INDEX_URL" if find_spec("pip") else "UV_DEFAULT_INDEX"
    monkeypatch.setenv(mirror, "https://files.example/simple")
    chosen = settings.load()
    chosen.feed = FeedConfig(kind="custom", url="https://feed.example")
    settings.save(chosen)
    assert out_of_reach(places()) == []
    assert set(network.asked) == {"feed.example", "files.example", "market.example"}
    network.shown = {"feed.example": BLOCKED}
    assert ["feed.example" in told for told in out_of_reach(places())] == [True]
