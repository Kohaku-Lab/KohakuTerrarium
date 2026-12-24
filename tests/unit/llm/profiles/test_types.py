"""How providers, presets and profiles are written to the file and read again."""

import pytest

from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset, LLMProfile

CODEX = {"backend_type": "codex", "provider_name": "codex"}


@pytest.mark.parametrize(
    "data, fields, written",
    [
        ({}, {"backend_type": "openai"}, {"backend_type": "openai"}),
        ({"provider": "codex"}, {"backend_type": "codex"}, {"backend_type": "codex"}),
        (
            {
                "backend_type": "anthropic",
                "base_url": "http://h",
                "api_key_env": "K",
                "provider_name": "p",
                "provider_native_tools": ["a", "b"],
                "parallel": False,
            },
            {"parallel": False},
            None,
        ),
        ({"backend_type": "openai", "parallel": True}, {"parallel": True}, None),
        (
            {"backend_type": "openai", "parallel": "no"},
            {"parallel": None},
            {"backend_type": "openai"},
        ),
        (
            {"backend_type": "openai", "provider_native_tools": "none"},
            {"provider_native_tools": []},
            {"backend_type": "openai"},
        ),
        (
            {"backend_type": "openai", "provider_native_tools": ["x", "", None, 7]},
            {"provider_native_tools": ["x", "7"]},
            {"backend_type": "openai", "provider_native_tools": ["x", "7"]},
        ),
        # Codex has tools of its own: leaving them out is not the same as wanting none
        (CODEX, {"provider_native_tools": None}, None),
        ({**CODEX, "provider_native_tools": []}, {"provider_native_tools": []}, None),
        (
            {"backend_type": "codex", "provider_name": "proxy"},
            {"provider_native_tools": []},
            None,
        ),
    ],
)
def test_a_provider(data, fields, written):
    backend = LLMBackend.from_dict("b", data)
    assert {name: getattr(backend, name) for name in fields} == fields
    assert backend.to_dict() == (data if written is None else written)
    assert backend.name == "b"


SIZES = {"max_context": 256000, "max_output": 65536}
WHOLE = {
    "model": "m",
    "provider": "codex",
    "max_context": 100,
    "max_output": 50,
    "temperature": 0.0,
    "reasoning_effort": "high",
    "service_tier": "priority",
    "extra_body": {"reasoning": {"effort": "high"}},
    "retry_policy": {"max": 3},
    "context_window": 1_000_000,
}


@pytest.mark.parametrize(
    "data, written",
    [
        ({"model": "m"}, {"model": "m", **SIZES}),
        (
            {
                **WHOLE,
                "provider_native_tools": [],
                "variation_groups": {"r": {"low": {}}},
            },
            None,
        ),
        ({"backend": "codex"}, {"model": "", "provider": "codex", **SIZES}),
        (
            {"model": "m", "provider": "openai", "backend": "codex"},
            {"model": "m", "provider": "openai", **SIZES},
        ),
        ({"model": "m", "variation_groups": None}, {"model": "m", **SIZES}),
        *(
            ({"model": "m", "context_window": bad}, {"model": "m", **SIZES})
            for bad in (0, -3, "1m", True, 1.5)
        ),
        *(
            ({"model": "m", "context_aliases": bad}, {"model": "m", **SIZES})
            for bad in ({"x": 0}, {"x": "1m"}, {"x": True}, {"": 5}, ["x"], "x")
        ),
    ],
)
def test_a_preset(data, written):
    preset = LLMPreset.from_dict("p", data)
    assert preset.to_dict() == (data if written is None else written)
    assert LLMPreset.from_dict("p", preset.to_dict()) == preset


@pytest.mark.parametrize(
    "data, fields, written",
    [
        ({"model": "m"}, {"backend_native_tools": []}, {"model": "m", **SIZES}),
        (
            {
                **WHOLE,
                "backend_type": "codex",
                "base_url": "http://h",
                "api_key_env": "K",
                "selected_variations": {"reasoning": "high"},
            },
            {"provider": "codex", "backend_type": "codex"},
            None,
        ),
        # old files named the kind of provider as the provider
        (
            {"model": "m", "provider": "codex"},
            {"provider": "", "backend_type": "codex"},
            {"model": "m", "backend_type": "codex", **SIZES},
        ),
        (
            {"model": "m", "provider": "openai", "backend_type": "anthropic", **SIZES},
            {"provider": "openai", "backend_type": "anthropic"},
            None,
        ),
        (
            {"model": "m", "provider": "my-enterprise", **SIZES},
            {"provider": "my-enterprise", "backend_type": ""},
            None,
        ),
        (
            {"model": "m", "backend": "gemini"},
            {"provider": "gemini"},
            {"model": "m", "provider": "gemini", **SIZES},
        ),
    ],
)
def test_a_profile(data, fields, written):
    profile = LLMProfile.from_dict("p", data)
    assert {name: getattr(profile, name) for name in fields} == fields
    assert profile.to_dict() == (data if written is None else written)


@pytest.mark.parametrize("tools, read", [("bad", []), (["a", None, 3], ["a", "3"])])
def test_the_native_tools_of_a_profile(tools, read):
    data = {"model": "m", "backend_native_tools": tools}
    assert LLMProfile.from_dict("p", data).backend_native_tools == read


REASONING = {"high": {"reasoning_effort": "high"}}
CONTEXT = {"long": {"max_context": 900_000}, "1m": {"max_context": 1_000_000}}


class TestAContextGroupOfAnOldFile:
    """Older KT reads the same file: a preset nobody changed is written as it was."""

    @pytest.fixture
    def preset(self):
        groups = {"context": CONTEXT, "reasoning": REASONING}
        return LLMPreset.from_dict("p", {"model": "m", "variation_groups": groups})

    def test_it_becomes_a_window_and_names_for_sizes(self, preset):
        assert preset.variation_groups == {"reasoning": REASONING}
        assert preset.context_window == 1_000_000
        assert preset.context_aliases == {"long": 900_000}
        assert LLMPreset.from_dict("p", preset.to_dict()) == preset
        made = LLMPreset(name="p", model="m", variation_groups={"context": CONTEXT})
        assert (made.variation_groups, made.context_window) == ({}, 1_000_000)

    def test_it_is_written_as_it_was_until_the_groups_change(self, preset):
        old = {"context": CONTEXT, "reasoning": REASONING}
        stored = preset.to_stored_dict()
        assert stored["variation_groups"] == old
        assert not {"context_window", "context_aliases"} & stored.keys()
        assert LLMPreset.from_dict("p", stored) == preset
        preset.max_output, preset.context_window = 1234, 2_000_000
        stored = preset.to_stored_dict()
        assert (stored["max_output"], stored["context_window"]) == (1234, 2_000_000)
        assert stored["variation_groups"] == old
        preset.variation_groups = {}
        stored = preset.to_stored_dict()
        assert "variation_groups" not in stored
        assert stored["context_aliases"] == {"long": 900_000}
        assert LLMPreset.from_dict("p", stored).context_aliases == {"long": 900_000}

    def test_an_edited_copy_takes_it_over(self, preset):
        edited = LLMPreset(
            name="p",
            model="m",
            max_output=99,
            context_window=1_000_000,
            variation_groups={"reasoning": REASONING},
        )
        edited.inherit_context_fold(preset)
        assert edited.context_aliases == {"long": 900_000}
        assert edited.to_stored_dict()["variation_groups"]["context"] == CONTEXT
        fresh = LLMPreset(name="p", model="m")
        fresh.inherit_context_fold(None)
        assert fresh.to_stored_dict() == fresh.to_dict()

    def test_a_group_that_changes_more_than_the_size_stays(self):
        groups = {"context": {"1m": {"max_context": 1_000_000, "max_output": 1}}}
        preset = LLMPreset.from_dict("p", {"model": "m", "variation_groups": groups})
        assert (preset.variation_groups, preset.context_window) == (groups, None)
        assert preset.to_stored_dict()["variation_groups"] == groups
