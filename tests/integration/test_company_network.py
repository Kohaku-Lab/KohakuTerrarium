"""KT in the network of a company: a proxy with a sign-in and its own certificates."""

import hashlib
import json

import pytest
import yaml

from kohakuterrarium.launcher.feeds import FeedError, fetch_manifest
from kohakuterrarium.launcher.settings import AppSettings, FeedConfig
from kohakuterrarium.llm.discovery import ModelDiscoveryError, discover_models
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.recovery.refusal import refusal_of
from kohakuterrarium.packages.git_backend import clone_repo
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.packages.marketplace.types import MarketplaceError
from kohakuterrarium.utils.fetching.errors import FetchError
from kohakuterrarium.utils.fetching.files import continue_file
from kohakuterrarium.utils.refusal import told_apart
from tests.helpers.company_network import CompanyNetwork

ARCHIVE = b"a browser" * 1000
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

    async def git():
        clone_repo("https://git.example/tools", tmp_path / "tools")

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
            refusal, _ = told_apart(str(error.value)) or pytest.fail(str(error.value))
            found[ask.__name__] = refusal.kind
            assert any(host in str(error.value) for host in (network.address, *hosts))
            assert "p@ss" not in str(error.value) and "p%40ss" not in str(error.value)
        return found

    every = ("market", "file", "feed", "models", "git", "chat")

    # no name and password: each asks once and says what the proxy wants
    monkeypatch.setenv("HTTPS_PROXY", network.address)
    assert await told_by_each() == dict.fromkeys(every, "proxy_sign_in")
    assert network.asked.count("files.example") == 1

    # signed in, but the certificates of the company are not known here
    monkeypatch.setenv("HTTPS_PROXY", f"http://ann:p%40ss@{network.address}")
    assert await told_by_each() == dict.fromkeys(every, "untrusted")

    # the company lets nobody to these sites
    monkeypatch.setenv("SSL_CERT_FILE", str(network.authority))
    network.closed = hosts
    assert await told_by_each() == dict.fromkeys(every, "proxy")

    # all is set: the same calls work, without a restart
    network.closed = set()
    assert await market() == ["tools-of-ours"]
    assert await file()
    assert await feed() == 1
    assert await models() == ["a/b"]
