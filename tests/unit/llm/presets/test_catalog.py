"""What packages add to the models KT ships."""

import shutil

import pytest

from kohakuterrarium.llm.presets import catalog
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.llm.presets.packages import merge_package_presets

SHIPPED = dict(get_all_presets())


def _package(name, *presets):
    return {"name": name, "llm_presets": list(presets) or None}


def _preset(name, model, provider="x"):
    return {"name": name, "provider": provider, "model": model}


def test_what_is_taken_from_a_package():
    broken = ({"name": "n", "model": "m"}, {"provider": "x", "model": "m"}, "junk")
    packages = [
        _package("a", {**_preset("m", "first"), "max_context": 9}, *broken),
        _package("b", _preset("m", "second"), _preset("k", "of-kt")),
        _package("empty"),
    ]
    merged = merge_package_presets(packages, {("x", "k")})
    assert merged == {("x", "m"): {"model": "first", "max_context": 9}}


@pytest.fixture
def fresh(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(catalog, "_all_presets_cache", None)
    monkeypatch.setattr(catalog, "_all_presets_key", None)
    yield tmp_path / "packages"
    catalog._all_presets_cache = catalog._all_presets_key = None


def test_the_models_follow_the_packages_that_are_installed(fresh):
    def install(name, provider, model):
        (fresh / name).mkdir(parents=True)
        (fresh / name / "kohaku.yaml").write_text(
            f"name: {name}\nllm_presets:\n"
            f"  - {{name: gpt-6-sol, provider: {provider}, model: {model}}}\n"
        )

    install("a", "px", "one")
    first = get_all_presets()
    assert first["px", "gpt-6-sol"]["model"] == "one"
    assert get_all_presets() is first
    install("b", "codex", "taken over")
    install("c", "py", "two")
    assert get_all_presets()["py", "gpt-6-sol"]["model"] == "two"
    assert get_all_presets()["codex", "gpt-6-sol"]["model"] == "gpt-6-sol"
    shutil.rmtree(fresh / "a")
    assert ("px", "gpt-6-sol") not in get_all_presets()


def test_packages_that_cannot_be_read_cost_none_of_the_models_of_kt(fresh, monkeypatch):
    def broken():
        raise RuntimeError("cannot be read")

    monkeypatch.setattr(catalog, "list_packages", broken)
    assert SHIPPED.keys() <= get_all_presets().keys()
