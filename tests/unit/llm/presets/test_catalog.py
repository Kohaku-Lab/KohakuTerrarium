"""The models KT ships: that the tables fit together, and what packages add."""

import shutil

import pytest

from kohakuterrarium.llm.presets import catalog
from kohakuterrarium.llm.presets.aliases import ALIASES, resolve_deprecated
from kohakuterrarium.llm.presets.catalog import get_all_presets, resolve_alias
from kohakuterrarium.llm.presets.packages import merge_package_presets
from kohakuterrarium.llm.profiles.variations import apply_variation_groups

SHIPPED = dict(get_all_presets())


def _of(provider):
    return {key: data for key, data in SHIPPED.items() if key[0] == provider}


def _groups(provider, name):
    return SHIPPED[provider, name].get("variation_groups", {})


@pytest.mark.parametrize("key", SHIPPED, ids="/".join)
def test_every_model_can_be_used_with_each_of_its_choices(key):
    data = SHIPPED[key]
    assert data["model"] and "provider" not in data
    assert type(data["max_context"]) is int and data["max_context"] > 0
    window = data.get("context_window")
    assert window is None or window >= data["max_context"]
    groups = data.get("variation_groups", {})
    assert "context" not in groups, "a size is written, not chosen from a list"
    for group, options in groups.items():
        for option in options:
            apply_variation_groups(data, groups, {group: option})


def test_short_and_old_names_lead_to_a_model_that_is_there():
    assert not [name for name, target in ALIASES.items() if target not in SHIPPED]
    assert resolve_alias("not-an-alias") is resolve_alias("grok-4") is None
    assert resolve_alias("gpt-5.4-or") == ("openrouter", "gpt-5.5")
    assert resolve_alias("gpt6") == ("codex", "gpt-6-astra")
    for old, new in (("kimi-k2.6", "kimi-k3.1-pro"), ("gpt-5.4", "gpt-5.5")):
        assert ("openrouter", old) not in SHIPPED
        assert resolve_deprecated(old, "openrouter") == [("openrouter", new)]
        assert ("openrouter", new) in SHIPPED


@pytest.mark.parametrize("direct", ["anthropic", "gemini"])
def test_every_model_of_a_provider_is_also_on_openrouter(direct):
    def models(provider):
        tails = (data["model"].rsplit("/", 1)[-1] for data in _of(provider).values())
        return {tail.replace(".", "-") for tail in tails}

    assert models(direct) - models("openrouter") == set()


class TestWhatOnlyOneProviderTakes:
    """A choice sent to a provider that does not know it fails the request."""

    def test_how_long_a_cache_lives(self):
        lifetimes = {t: {"extra_body.prompt_cache_ttl": t} for t in ("5m", "1h")}
        for provider, name in SHIPPED:
            expected = lifetimes if provider == "anthropic" else None
            assert _groups(provider, name).get("cache") == expected, name

    def test_the_levels_and_modes_of_gpt(self):
        for provider in ("codex", "openai", "openrouter"):
            for name in ("gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna"):
                groups = _groups(provider, name)
                assert "max" in groups["reasoning"], (provider, name)
                assert "ultra" not in groups["reasoning"], (provider, name)
                assert ("mode" in groups) is (provider != "codex"), (provider, name)
        preset = SHIPPED["openai", "gpt-5.6-sol"]
        chosen = {"reasoning": "max", "mode": "pro"}
        made = apply_variation_groups(preset, preset["variation_groups"], chosen)
        reasoning = made["extra_body"]["reasoning"]
        assert (reasoning["mode"], reasoning["effort"]) == ("pro", "max")

    def test_the_levels_and_speeds_of_codex(self):
        """``ultra`` and ``persistent`` are modes of its own client, not levels."""
        fastest = {"gpt-6-astra", "gpt-6.2-astra", "gpt-6.1-sol", "gpt-6.2-sol"}
        tiers = {"normal": {}, "fast": {"service_tier": "priority"}}
        ultrafast = {"ultrafast": {"service_tier": "ultrafast"}}
        for _, name in _of("codex"):
            groups = _groups("codex", name)
            levels = ["low", "medium", "high", "xhigh", "max"]
            assert list(groups["reasoning"]) == levels, name
            expected = {**tiers, **(ultrafast if name in fastest else {})}
            assert groups.get("speed", tiers) == expected, name

    def test_the_websocket(self):
        def on(data):
            return data.get("extra_body", {}).get("websocket_mode") is True

        assert on(SHIPPED["codex", "gpt-6-sol"]) and on(SHIPPED["openai", "gpt-5.5"])
        assert not any(map(on, _of("openrouter").values()))
        assert not on(SHIPPED["codex", "gpt-daybreak-blue-latest"])

    def test_a_token_in_the_other_header(self):
        for data in _of("glm-coding").values():
            assert data["extra_body"]["auth_as_bearer"] is True

    @pytest.mark.parametrize("name", ["claude-opus-5.6", "gemini-4-carbon"])
    def test_a_model_that_always_reasons_has_no_switch(self, name):
        reasoning = SHIPPED["openrouter", name]["extra_body"]["reasoning"]
        assert reasoning == {"enabled": True, "effort": "medium"}
        assert "off" not in _groups("openrouter", name)["reasoning"]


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
