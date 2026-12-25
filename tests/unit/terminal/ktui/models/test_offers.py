"""A provider's own list as picker items, and what choosing a row saves."""

from kohakuterrarium.llm.discovery.discovery import DiscoveredModel
from kohakuterrarium.llm.presets.drafts import catalog_rows
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.terminal.ktui.models.offers import (
    offer_items,
    offer_selector,
    save_request,
    with_lists,
)


def _preset(name: str, model: str, context: int, **more) -> None:
    save_profile(
        LLMPreset(name=name, model=model, provider="acme", max_context=context, **more)
    )


def _rows() -> dict[str, dict]:
    save_backend(LLMBackend(name="acme", backend_type="openai", base_url="http://x/v1"))
    _preset("mine", "saved", 64_000, context_window=64_000)
    _preset("old", "grown", 64_000)
    _preset("a", "twice", 1_000)
    _preset("b", "twice", 2_000)
    _preset("other", "elsewhere", 5_000)
    listed = [
        DiscoveredModel("new/one", name="New One", max_context=1_000_000),
        DiscoveredModel("saved", max_context=64_000),
        DiscoveredModel("grown", max_context=128_000),
        DiscoveredModel("twice", max_context=2_000),
        DiscoveredModel("other"),
        DiscoveredModel("levels", reasoning_levels=("low", "high")),
    ]
    return {row["id"]: row for row in catalog_rows("acme", listed)}


def _items(rows: dict[str, dict], current: str = "") -> dict[str, dict]:
    items = offer_items("acme", list(rows.values()), current)
    assert all(item["group"] == "acme · all" for item in items)
    return {item["value"].removeprefix("offer:acme/"): item for item in items}


class TestRows:
    def test_a_row_says_what_it_is_and_what_choosing_it_does(self):
        items = _items(_rows())
        shown = {key: (item["label"], item["detail"]) for key, item in items.items()}
        assert shown == {
            "new/one": ("New One · new/one", "1m context"),
            "saved": ("saved", "64k context · saved as mine"),
            "grown": ("grown", "128k context · updates old"),
            "twice": ("twice", None),
            # a preset of this name runs another model: the row is that preset
            "other": ("other · elsewhere", "5k context · saved as other"),
            "levels": ("levels", None),
        }

    def test_the_running_model_is_marked_under_its_saved_name(self):
        items = _items(_rows(), "acme/b")
        assert [key for key, item in items.items() if item["current"]] == ["twice"]
        assert items["twice"]["chosen"] == {"model": "b"}
        items = _items(_rows(), "acme/mine@x=y")
        assert [key for key, item in items.items() if item["current"]] == ["saved"]

    def test_only_a_missing_or_outdated_preset_is_saved(self):
        rows = _rows()
        assert [save_request(rows[key]) for key in ("saved", "twice", "other")] == [
            None
        ] * 3
        new = save_request(rows["new/one"])
        assert new["create_only"] is True and new["catalog_model_id"] == "new/one"
        assert (new["name"], new["model"]) == ("new-one", "new/one")
        grown = save_request(rows["grown"])
        assert (grown["name"], grown["max_context"]) == ("old", 128_000)
        assert "create_only" not in grown

    def test_the_selector_names_the_preset_and_the_options(self):
        rows = _rows()
        assert offer_selector("acme", rows["new/one"], "offer:x") == "acme/new-one"
        assert offer_selector("acme", rows["grown"], "offer:x") == "acme/old"
        answer = {"value": "offer:x", "choices": {"model": "b"}}
        assert offer_selector("acme", rows["twice"], answer) == "acme/b"
        assert offer_selector("acme", rows["twice"], "offer:x") == "acme/a"
        (group, _), *_ = _items(rows)["levels"]["choices"]
        answer = {"value": "offer:x", "choices": {group: "high"}}
        assert offer_selector("acme", rows["levels"], answer) == (
            f"acme/levels@{group}=high"
        )


def test_each_list_stands_next_to_the_presets_of_its_provider():
    presets = [{"group": g, "label": g} for g in ("a", "a", "b")]
    groups = [i["group"] for i in with_lists(presets, ["a", "b", "new"])]
    assert groups == ["a", "a", "a · all", "b", "b · all", "new · all"]
