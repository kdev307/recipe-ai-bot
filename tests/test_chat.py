import pytest
import requests

from backend import agent, main
from tests.conftest import FakeResponse

RECIPE = {
    "id": 7,
    "title": "Pasta",
    "image": "https://example.com/p.jpg",
    "sourceUrl": "https://example.com/pasta",
    "readyInMinutes": 20,
    "servings": 2,
    "summary": "<b>Good</b> &amp; quick",
    "extendedIngredients": [{"original": "200g pasta"}],
    "analyzedInstructions": [{"steps": [{"step": "Boil."}, {"step": "Serve."}]}],
    "nutrition": {
        "nutrients": [
            {"name": "Calories", "amount": 412.6, "unit": "kcal"},
            {"name": "Protein", "amount": 12.2, "unit": "g"},
        ]
    },
}


def ask(client, message="pasta", user="anonymous"):
    return client.post("/chat", json={"message": message, "user_id": user})


def test_successful_search_uses_one_api_call(client, spoon):
    spoon.replies["complexSearch"] = FakeResponse({"results": [RECIPE]})
    res = ask(client)
    assert res.status_code == 200
    body = res.json()["response"]
    assert body["text"] == "Try the pasta!"
    recipe = body["recipes"][0]
    assert recipe["summary"] == "Good & quick"
    assert recipe["ingredients"] == ["200g pasta"]
    assert recipe["steps"] == ["Boil.", "Serve."]
    assert recipe["nutrition"] == {
        "calories": "413", "protein": "12g", "carbs": None, "fat": None,
    }
    assert spoon.calls == ["complexSearch"]


def test_ingredient_fallback(client, spoon):
    spoon.replies = {
        "complexSearch": FakeResponse({"results": []}),
        "findByIngredients": FakeResponse([{"id": 7}]),
        "informationBulk": FakeResponse([RECIPE]),
    }
    recipe = ask(client).json()["response"]["recipes"][0]
    assert recipe["sourceUrl"] == "https://example.com/pasta"
    assert len(spoon.calls) == 3


def test_no_match(client, spoon):
    spoon.replies = {
        "complexSearch": FakeResponse({"results": []}),
        "findByIngredients": FakeResponse([]),
    }
    assert ask(client).json()["response"] == {"text": agent.NO_RESULTS, "recipes": []}


@pytest.mark.parametrize(
    "reply, expected",
    [
        (FakeResponse(status=402), "usage limit"),
        (FakeResponse(status=429), "usage limit"),
        (FakeResponse(status=401), "returned an error"),
        (FakeResponse(status=500), "returned an error"),
        (requests.ConnectionError("https://x/?apiKey=test-spoon-key"), "can't be reached"),
    ],
)
def test_api_failure_is_reported_without_leaking_key(client, spoon, caplog, reply, expected):
    spoon.replies["complexSearch"] = reply
    res = ask(client)
    assert res.status_code == 503
    assert expected in res.json()["detail"]
    assert "test-spoon-key" not in res.text + caplog.text


def test_llm_failure_still_returns_recipes(client, spoon, monkeypatch):
    def broken():
        raise RuntimeError("down")

    monkeypatch.setattr(agent, "get_llm", broken)
    spoon.replies["complexSearch"] = FakeResponse({"results": [RECIPE]})
    body = ask(client).json()["response"]
    assert body["text"] == agent.LLM_FAILED
    assert len(body["recipes"]) == 1


def test_unexpected_error_hides_internals(client, monkeypatch):
    def broken(_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(main, "run_agent", broken)
    res = ask(client)
    assert res.status_code == 500
    assert "secret detail" not in res.text


@pytest.mark.parametrize("message", ["", "   ", "x" * 1001])
def test_invalid_messages_rejected(client, spoon, message):
    assert ask(client, message).status_code == 422
    assert spoon.calls == []


def test_history_is_saved_in_order(client, spoon):
    spoon.replies["complexSearch"] = FakeResponse({"results": [RECIPE]})
    ask(client, "first", "history-user")
    ask(client, "second", "history-user")
    rows = client.get("/conversations/history-user").json()
    assert [r["user_message"] for r in rows] == ["first", "second"]
