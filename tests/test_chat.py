import json

import groq
import httpx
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


class Reply:
    """A finished chat stream. status_code is 503 or 500 when the stream ended in an error."""

    def __init__(self, response):
        self.response, self.headers, self.text = response, response.headers, response.text
        self.status_code = response.status_code
        self.events = []
        if response.status_code != 200:
            return
        self.events = [json.loads(line) for line in response.text.splitlines()]
        last = self.events[-1]
        if last["type"] == "error":
            self.status_code = 500 if "Something went wrong" in last["detail"] else 503

    def json(self):
        if self.status_code != 200:
            return self.events[-1] if self.events else self.response.json()
        recipes = [e["recipes"] for e in self.events if e["type"] == "recipes"]
        assert len(recipes) <= 1
        return {
            "response": {
                "text": self.events[-1]["text"],
                "recipes": recipes[0] if recipes else [],
            }
        }

    @property
    def chat_id(self):
        return self.events[0]["id"]


def ask(client, message="pasta", chat_id="same"):
    """Continue this client's latest chat, or pass chat_id=None to start a new one."""
    if chat_id == "same":
        chat_id = getattr(client, "chat_id", None)
    reply = Reply(client.post("/chat", json={"message": message, "chat_id": chat_id}))
    if reply.events:
        client.chat_id = reply.chat_id
    return reply


def messages(client):
    return client.get(f"/chats/{client.chat_id}").json()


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


def test_ingredient_fallback(client, spoon, plan):
    plan(ingredients=["pasta", "cheese"])
    spoon.replies = {
        "complexSearch": FakeResponse({"results": []}),
        "findByIngredients": FakeResponse([{"id": 7}]),
        "informationBulk": FakeResponse([RECIPE]),
    }
    recipe = ask(client).json()["response"]["recipes"][0]
    assert recipe["sourceUrl"] == "https://example.com/pasta"
    assert len(spoon.calls) == 3
    assert spoon.params[1]["ingredients"] == "pasta,cheese"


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
        (FakeResponse(status=429), "busy"),
        (FakeResponse(status=401), "returned an error"),
        (FakeResponse(status=500), "can't be reached"),
        (requests.ConnectionError("test-spoon-key"), "can't be reached"),
    ],
)
def test_api_failure_is_reported_without_leaking_key(client, spoon, caplog, reply, expected):
    spoon.replies["complexSearch"] = reply
    res = ask(client)
    assert res.status_code == 503
    assert expected in res.json()["detail"]
    assert "test-spoon-key" not in res.text + caplog.text


def test_key_is_sent_in_a_header_only(client, spoon):
    spoon.replies["complexSearch"] = FakeResponse({"results": [RECIPE]})
    ask(client)
    assert spoon.headers["x-api-key"] == "test-spoon-key"
    assert "test-spoon-key" not in str(spoon.params)


def test_rate_limit_is_retried_once(client, spoon):
    ok = FakeResponse({"results": [RECIPE]})
    spoon.replies["complexSearch"] = [FakeResponse(status=429), ok]
    assert ask(client).status_code == 200
    spoon.replies["complexSearch"] = [FakeResponse(status=429), FakeResponse(status=429), ok]
    assert ask(client).status_code == 503
    assert len(spoon.calls) == 4


def test_llm_failure_still_returns_recipes(client, spoon, monkeypatch):
    def broken():
        raise RuntimeError("down")

    monkeypatch.setattr(agent, "get_llm", broken)
    spoon.replies["complexSearch"] = FakeResponse({"results": [RECIPE]})
    body = ask(client).json()["response"]
    assert body["text"] == agent.LLM_FAILED
    assert len(body["recipes"]) == 1


def test_unexpected_error_hides_internals(client, monkeypatch):
    def broken(*_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(main, "run_agent", broken)
    res = ask(client)
    assert res.status_code == 500
    assert "secret detail" not in res.text


@pytest.mark.parametrize("message", ["", "   ", "x" * 1001])
def test_invalid_messages_rejected(client, spoon, message):
    assert ask(client, message).status_code == 422
    assert spoon.calls == []


def test_planner_failure_asks_for_a_retry_without_searching(client, spoon, monkeypatch):
    def broken(*_):
        raise RuntimeError("down")

    monkeypatch.setattr(agent, "ask_planner", broken)
    res = ask(client, "peas, but I'm allergic to nuts")
    assert res.status_code == 503 and "try again" in res.json()["detail"]
    assert spoon.calls == []


def test_llm_rate_limit_does_not_spend_recipe_quota(client, spoon, monkeypatch):
    def limited(*_):
        response = httpx.Response(429, request=httpx.Request("POST", "https://x"))
        raise groq.RateLimitError("limit", response=response, body=None)

    monkeypatch.setattr(agent, "ask_planner", limited)
    res = ask(client)
    assert res.status_code == 503 and "busy" in res.json()["detail"]
    assert spoon.calls == []


def test_general_question_uses_no_quota(client, spoon, plan):
    plan("answer")
    body = ask(client, "hello").json()["response"]
    assert body == {"text": "Try the pasta!", "recipes": []}
    assert spoon.calls == []


def test_follow_up_loads_recipe_already_shown(client, spoon, plan):
    spoon.replies = {
        "complexSearch": FakeResponse({"results": [RECIPE]}),
        "7/information": FakeResponse(RECIPE),
    }
    ask(client)
    seen = plan("recipe", recipe_id=7)
    assert ask(client, "first one").json()["response"]["recipes"][0]["id"] == 7
    assert spoon.calls == ["complexSearch", "7/information"]
    assert seen[-1][0]["user_message"] == "pasta"


def test_unknown_recipe_asks_which_one(client, spoon, plan):
    spoon.replies["complexSearch"] = FakeResponse({"results": [RECIPE]})
    ask(client)
    plan("recipe", recipe_id=999)
    body = ask(client, "the ninth one").json()["response"]
    assert "Which recipe do you mean?" in body["text"] and "1. Pasta" in body["text"]
    assert body["recipes"] == []
    assert spoon.calls == ["complexSearch"]
