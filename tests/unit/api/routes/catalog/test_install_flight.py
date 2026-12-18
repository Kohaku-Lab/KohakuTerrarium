"""Unit tests for :mod:`kohakuterrarium.api.routes.catalog.install_flight`."""

import asyncio

import pytest

from kohakuterrarium.api.routes.catalog.install_flight import (
    InstallConflictError,
    InstallFlight,
    install_identity,
)


class TestInstallIdentity:
    def test_marketplace_spec_uses_the_package_name(self):
        assert install_identity("@kt-biome") == "kt-biome"
        assert install_identity("@kt-biome@v1.0.0") == "kt-biome"
        assert install_identity("@default/kt-biome") == "kt-biome"

    def test_invalid_marketplace_spec_falls_back_to_the_spec(self):
        assert install_identity("@") == "@"

    def test_url_and_path_are_normalised(self):
        assert (
            install_identity("https://example.com/org/pkg.git/")
            == "https://example.com/org/pkg"
        )
        assert install_identity(" /tmp/packs/my-pack/ ") == "/tmp/packs/my-pack"

    def test_explicit_name_wins_for_urls_and_paths(self):
        assert install_identity("https://example.com/org/pkg.git", "pkg") == "pkg"
        assert install_identity("/tmp/local", "named") == "named"


class TestInstallFlight:
    async def test_same_identity_and_intent_shares_one_install(self):
        flight = InstallFlight()
        calls = []
        release = asyncio.Event()

        async def install():
            calls.append("run")
            await release.wait()
            return "pkg"

        first = asyncio.create_task(flight.run("pkg", "@pkg", install))
        await asyncio.sleep(0)
        second = asyncio.create_task(flight.run("pkg", "@pkg", install))
        await asyncio.sleep(0)
        release.set()
        gathered = await asyncio.wait_for(asyncio.gather(first, second), 5)
        assert gathered == ["pkg", "pkg"]
        assert calls == ["run"]

    async def test_different_intent_conflicts(self):
        flight = InstallFlight()
        release = asyncio.Event()
        calls = []

        async def install():
            calls.append("run")
            await release.wait()
            return "pkg"

        first = asyncio.create_task(flight.run("pkg", "@pkg", install))
        await asyncio.sleep(0)
        with pytest.raises(InstallConflictError, match="already in progress"):
            await asyncio.wait_for(flight.run("pkg", "@pkg@v2", install), 5)
        release.set()
        assert await asyncio.wait_for(first, 5) == "pkg"
        assert calls == ["run"]

    async def test_after_completion_a_new_install_runs(self):
        flight = InstallFlight()
        calls = []

        async def install():
            calls.append("run")
            return f"pkg-{len(calls)}"

        assert await asyncio.wait_for(flight.run("pkg", "@pkg", install), 5) == "pkg-1"
        assert await asyncio.wait_for(flight.run("pkg", "@pkg", install), 5) == "pkg-2"
        assert calls == ["run", "run"]

    async def test_failure_reaches_all_waiters_and_allows_retry(self):
        flight = InstallFlight()
        release = asyncio.Event()
        calls = []

        async def failing():
            calls.append("fail")
            await release.wait()
            raise RuntimeError("boom")

        async def ok():
            calls.append("ok")
            return "pkg"

        first = asyncio.create_task(flight.run("pkg", "@pkg", failing))
        await asyncio.sleep(0)
        second = asyncio.create_task(flight.run("pkg", "@pkg", failing))
        await asyncio.sleep(0)
        release.set()
        for task in (first, second):
            with pytest.raises(RuntimeError, match="boom"):
                await asyncio.wait_for(task, 5)
        assert await asyncio.wait_for(flight.run("pkg", "@pkg", ok), 5) == "pkg"
        assert calls == ["fail", "ok"]
