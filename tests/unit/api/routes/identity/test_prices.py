"""What the API says of the price of a model."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.identity import llm as llm_routes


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
    assert ask("codex/gpt-6-sol@no-such=thing")["price"] == price
    assert ask("somewhere/some-model")["price"] is None
