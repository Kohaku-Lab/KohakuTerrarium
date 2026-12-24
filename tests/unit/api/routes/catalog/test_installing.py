"""Packages: found, installed once however often it is asked, and changed."""

import asyncio

import pytest

from kohakuterrarium.api.routes.catalog import marketplace, packages
from kohakuterrarium.api.routes.catalog.install_flight import install_identity
from kohakuterrarium.packages.marketplace import marketplace as market
from kohakuterrarium.packages.marketplace.types import (
    IncompatibleFrameworkError,
    InvalidSpecError,
    MarketplaceNotFoundError,
    MarketplaceUnavailableError,
)
from kohakuterrarium.studio.catalog.packages.packages import Installed


@pytest.mark.parametrize(
    "spec, name, same",
    [
        ("@kt-biome", None, "kt-biome"),
        ("@kt-biome@v1.0.0", None, "kt-biome"),
        ("@default/kt-biome", None, "kt-biome"),
        ("@", None, "@"),
        ("https://example.com/org/pkg.git/", None, "https://example.com/org/pkg"),
        (" /tmp/packs/my-pack/ ", None, "/tmp/packs/my-pack"),
        ("https://example.com/org/pkg.git", "pkg", "pkg"),
    ],
)
def test_requests_for_the_same_package_are_known_as_such(spec, name, same):
    assert install_identity(spec, name) == same


async def test_a_package_asked_for_several_times_is_installed_once(shelf, monkeypatch):
    begun, release, runs = asyncio.Event(), asyncio.Event(), []

    async def installs(_, **what):
        runs.append(what["source"])
        begun.set()
        await release.wait()
        if len(runs) == 1:
            raise RuntimeError("clone failed")
        return Installed("kt-biome")

    for module in (marketplace, packages):
        monkeypatch.setattr(module, "run_in_io_executor", installs)

    def ask(status, spec="@kt-biome"):
        asked = shelf.ask("POST", "/marketplace/install", status, spec=spec)
        return asyncio.create_task(asyncio.wait_for(asked, 5))

    first = ask(500)
    await begun.wait()
    second = ask(500)
    # Another version, or the same from the other page, waits for nothing.
    await ask(409, "@kt-biome@v1.0.0")
    other = shelf.ask("POST", "/packages/install", 409, url="@kt-biome@v2")
    await asyncio.wait_for(other, 5)
    release.set()
    for answer in await asyncio.gather(first, second):
        assert "clone failed" in answer["detail"]
    assert runs == ["@kt-biome"]
    assert (await ask(200))["name"] == "kt-biome"
    assert len(runs) == 2


@pytest.mark.parametrize(
    "error, status",
    [
        (MarketplaceNotFoundError("why"), 404),
        (InvalidSpecError("why"), 404),
        (IncompatibleFrameworkError("why"), 409),
        (MarketplaceUnavailableError("why"), 503),
        (ValueError("why"), 400),
        (RuntimeError("why"), 500),
    ],
)
async def test_an_installation_that_fails_says_why(shelf, monkeypatch, error, status):
    def fails(**_):
        raise error

    monkeypatch.setattr(marketplace, "install_and_tell", fails)
    answer = await shelf.ask("POST", "/marketplace/install", status, spec="@x")
    assert "why" in answer["detail"]


async def test_a_marketplace_that_cannot_be_read(shelf, monkeypatch):
    async def away(*_, **__):
        raise MarketplaceUnavailableError("offline")

    monkeypatch.setattr(market, "fetch_marketplace", away)
    for url in ("packages", "packages/x", "search"):
        answer = await shelf.ask("GET", f"/marketplace/{url}", 503)
        assert "offline" in answer["detail"]
    await shelf.ask("POST", "/marketplace/refresh", 503)


@pytest.mark.parametrize(
    "result, status, said",
    [
        ((0, "Updated: a"), 200, "ok"),
        ((0, "Already the newest: a"), 200, "newest"),
        ((0, "Skipped non-git package: a"), 200, "skipped"),
        ((1, "unknown: a"), 500, None),
    ],
)
async def test_an_update_says_whether_it_brought_something(
    shelf, monkeypatch, result, status, said
):
    outcome = (*result, Installed("a"))
    monkeypatch.setattr(packages, "update_and_tell", lambda name: outcome)
    answer = await shelf.ask("POST", "/packages/a/update", status)
    assert answer.get("status") == said
    assert result[1] in (answer.get("message") or answer["detail"])


async def test_the_files_of_a_package(shelf):
    folder = shelf.packages / "alpha"
    folder.mkdir(parents=True)
    (folder / "README.md").write_text("hello", encoding="utf-8")
    url = "/packages/alpha/files"
    read = await shelf.ask("GET", f"{url}/README.md")
    assert (read["content"], read["encoding"]) == ("hello", "utf-8")
    large = "x" * 1_200_000
    new = {"content": large, "sha256_expected": read["sha256"]}
    await shelf.ask("PUT", f"{url}/README.md", **new)
    assert (await shelf.ask("GET", f"{url}/README.md"))["content"] == large
    # Somebody else wrote it since it was read.
    await shelf.ask("PUT", f"{url}/README.md", 409, **{**new, "content": "late"})
    outside = f"{url}/..%2F..%2Foutside.md"
    await shelf.ask("GET", outside, 403)
    await shelf.ask("PUT", outside, 403, content="x")
    assert [row["path"] for row in await shelf.ask("GET", url)] == ["README.md"]
    assert (folder / "README.md").read_text(encoding="utf-8") == large
    await shelf.ask("GET", "/packages/ghost/files", 404)
    await shelf.ask("POST", "/packages/uninstall", 404, name="ghost")


async def test_everything_that_packages_bring_is_listed_by_kind(shelf):
    folder = shelf.packages / "beta"
    folder.mkdir(parents=True)
    (folder / "kohaku.yaml").write_text(
        "name: beta\nversion: '0.3'\n"
        "plugins: [{name: sandbox, description: gating}]\n"
        "tools: [{name: grep_tool, module: beta.grep}]\n"
        "llm_presets: [{name: claude-opus}]\n"
        "drive_registrations: [{name: goal, kind: goal}]\n"
        "chat_apps: [{name: discord, module: m, class: C}]\n"
    )
    entries = await shelf.ask("GET", "/extensions")
    assert [(one["kind"], one["name"]) for one in entries] == [
        ("chat-app", "discord"),
        ("drive-registration", "goal"),
        ("llm-preset", "claude-opus"),
        ("plugin", "sandbox"),
        ("tool", "grep_tool"),
    ]
    one = await shelf.ask("GET", "/extensions/plugin/sandbox")
    assert (one["package"], one["description"]) == ("beta", "gating")
    await shelf.ask("GET", "/extensions/plugin/ghost", 404)
