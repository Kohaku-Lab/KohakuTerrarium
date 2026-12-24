"""Unit tests for :func:`kohakuterrarium.packages.install.install_package_spec`.

Here is what it refuses; what it installs is in ``test_update_package.py``.
"""

import pytest

from kohakuterrarium.packages import install as install_mod


class TestSpecRouting:
    def test_editable_rejected_for_at_spec(self, monkeypatch):
        # Even with marketplace stubbed, the wrapper must refuse the
        # combo before delegating.
        with pytest.raises(ValueError, match="editable"):
            install_mod.install_package_spec("@kt-biome", editable=True)

    def test_marketplace_resolve_propagates(self, monkeypatch):
        # MarketplaceNotFoundError must bubble through unchanged so the
        # CLI / API layer can surface its message.
        from kohakuterrarium.packages.marketplace.types import (
            MarketplaceNotFoundError,
        )

        def raise_not_found(_spec: str):
            raise MarketplaceNotFoundError("no such package")

        monkeypatch.setattr(install_mod.marketplace, "resolve_sync", raise_not_found)
        with pytest.raises(MarketplaceNotFoundError):
            install_mod.install_package_spec("@nope")

    def test_path_ref_misuse_gets_disambiguating_hint(self, monkeypatch):
        # ``kt install @kt-biome/creatures/general`` is a config *path
        # reference*, not an install spec — the error must say so and
        # point at ``kt install @kt-biome``.
        from kohakuterrarium.packages.marketplace.types import (
            MarketplaceNotFoundError,
        )

        def raise_not_found(_spec: str):
            raise MarketplaceNotFoundError(
                "No marketplace entry named 'creatures/general' " "in source 'kt-biome'"
            )

        monkeypatch.setattr(install_mod.marketplace, "resolve_sync", raise_not_found)
        with pytest.raises(MarketplaceNotFoundError, match="kt install @kt-biome"):
            install_mod.install_package_spec("@kt-biome/creatures/general")
