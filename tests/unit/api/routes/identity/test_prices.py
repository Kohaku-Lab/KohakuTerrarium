"""What the API says of the price of a model."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.identity import llm as llm_routes
from kohakuterrarium.llm.profiles.backends import save_yaml_store


def ask(model):
    app = FastAPI()
    app.include_router(llm_routes.router, prefix="/settings")
    response = TestClient(app).get("/settings/prices", params={"model": model})
    assert response.status_code == 200
    return response.json()


def test_a_preset_is_answered_with_the_price_of_the_model_behind_it():
    answer = ask("codex/gpt-6-sol@reasoning=high")
    assert answer["model"] == "gpt-6-sol" and answer["subscription"] is True
    price = {"input": 2, "cached": 0.2, "cache_write": 2.5, "output": 10}
    assert answer["price"] == price
    assert (answer["long"]["input"], answer["long_above"]) == (4, 272_000)
    assert answer["source"].startswith("https://") and answer["read_on"]


def test_a_preset_of_the_user_has_the_price_of_its_model():
    save_yaml_store(
        {
            "backends": {"mine": {"backend_type": "openai", "base_url": "http://x"}},
            "presets": {"mine": {"daily": {"model": "claude-sonnet-5.6"}}},
        }
    )
    answer = ask("mine/daily")
    assert (answer["provider"], answer["model"]) == ("mine", "claude-sonnet-5.6")
    assert answer["price"]["output"] == 10 and answer["subscription"] is False


def test_an_unknown_model_has_no_price_and_is_no_error():
    for model in ("", "somewhere/some-model"):
        answer = ask(model)
        assert answer["price"] is None and answer["read_on"] == ""


def test_a_variation_that_is_gone_does_not_hide_the_price():
    answer = ask("codex/gpt-6-sol@no-such=thing")
    assert answer["price"]["input"] == 2 and answer["subscription"] is True
