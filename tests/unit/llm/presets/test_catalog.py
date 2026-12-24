"""Presets that installed packages add to the ones KT ships."""

import shutil

import pytest

from kohakuterrarium.llm.presets import catalog as presets_mod
from kohakuterrarium.llm.presets.catalog import get_all_presets


@pytest.fixture(autouse=True)
def reset_preset_caches():
    """Clear module-global preset caches before AND after each test."""
    presets_mod._all_presets_cache = None
    presets_mod._all_presets_key = None
    yield
    presets_mod._all_presets_cache = None
    presets_mod._all_presets_key = None


class TestPackagePresetMerge:
    def test_package_preset_added_under_its_provider(self, monkeypatch):
        monkeypatch.setattr(
            presets_mod,
            "list_packages",
            lambda: [
                {
                    "name": "pkg-a",
                    "llm_presets": [
                        {
                            "name": "fancy-model",
                            "provider": "my-provider",
                            "model": "fancy-1",
                            "max_context": 5000,
                        }
                    ],
                }
            ],
        )
        allp = get_all_presets()
        assert ("my-provider", "fancy-model") in allp
        entry = allp[("my-provider", "fancy-model")]
        # provider + name stripped from the stored body
        assert entry == {"model": "fancy-1", "max_context": 5000}

    def test_package_preset_without_name_or_provider_skipped(self, monkeypatch):
        monkeypatch.setattr(
            presets_mod,
            "list_packages",
            lambda: [
                {
                    "name": "pkg-b",
                    "llm_presets": [
                        {"provider": "p", "model": "m"},  # no name
                        {"name": "n", "model": "m"},  # no provider
                        "not-a-dict",
                    ],
                }
            ],
        )
        allp = get_all_presets()
        # nothing from pkg-b made it in
        assert ("p", "n") not in allp

    def test_package_preset_does_not_override_builtin(self, monkeypatch):
        monkeypatch.setattr(
            presets_mod,
            "list_packages",
            lambda: [
                {
                    "name": "pkg-c",
                    "llm_presets": [
                        {
                            "name": "gpt-6-sol",
                            "provider": "codex",
                            "model": "HIJACKED",
                        }
                    ],
                }
            ],
        )
        allp = get_all_presets()
        assert allp[("codex", "gpt-6-sol")]["model"] == "gpt-6-sol"

    def test_duplicate_package_preset_first_wins(self, monkeypatch):
        monkeypatch.setattr(
            presets_mod,
            "list_packages",
            lambda: [
                {
                    "name": "pkg-d",
                    "llm_presets": [
                        {"name": "dupe", "provider": "px", "model": "first"},
                        {"name": "dupe", "provider": "px", "model": "second"},
                    ],
                }
            ],
        )
        allp = get_all_presets()
        assert allp[("px", "dupe")]["model"] == "first"

    def test_package_scan_failure_is_swallowed(self, monkeypatch):
        def _boom():
            raise RuntimeError("package scan exploded")

        monkeypatch.setattr(presets_mod, "list_packages", _boom)
        # built-in presets still resolve despite the package scan failing
        allp = get_all_presets()
        assert ("codex", "gpt-6-sol") in allp

    def test_cache_follows_the_installed_package_set(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        packages = tmp_path / "packages"

        def install(name, preset, provider, model):
            (packages / name).mkdir(parents=True)
            (packages / name / "kohaku.yaml").write_text(
                f"name: {name}\nllm_presets:\n"
                f"  - {{name: {preset}, provider: {provider}, model: {model}}}\n"
            )

        install("a", "m1", "px", "one")
        first = get_all_presets()
        assert first[("px", "m1")]["model"] == "one"
        assert get_all_presets() is first
        install("b", "m2", "py", "two")
        assert get_all_presets()[("py", "m2")]["model"] == "two"
        shutil.rmtree(packages / "a")
        assert ("px", "m1") not in get_all_presets()
