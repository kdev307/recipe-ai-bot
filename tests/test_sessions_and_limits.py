from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from backend import limits, main, spoonacular
from backend.sessions import COOKIE_NAME
from db.models import ChatSession, SessionLocal, utcnow
from tests.conftest import FakeResponse
from tests.test_chat import RECIPE, ask


@pytest.fixture
def found(spoon):
    spoon.replies = {
        "complexSearch": FakeResponse({"results": [RECIPE]}),
        "7/information": FakeResponse(RECIPE),
    }
    return spoon


def test_history_keeps_order_and_only_permitted_recipe_fields(client, found):
    ask(client, "first")
    ask(client, "second")
    rows = client.get("/history").json()
    assert [r["user_message"] for r in rows] == ["first", "second"]
    assert rows[0]["recipes"] == [
        {"id": 7, "title": "Pasta", "image": "https://example.com/p.jpg"}
    ]


def test_sessions_are_private(client, found):
    ask(client)
    with TestClient(main.app) as other:
        assert other.get("/history").json() == []
        assert other.get("/recipes/7").status_code == 404
        ask(other, "other")
        assert [r["user_message"] for r in other.get("/history").json()] == ["other"]
    assert [r["user_message"] for r in client.get("/history").json()] == ["pasta"]
    assert client.get("/conversations/anonymous").status_code == 404


def test_cookie_is_protected_and_only_its_hash_is_stored(client, found):
    header = ask(client).headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header
    with SessionLocal() as db:
        stored = db.query(ChatSession).one().token_hash
    assert client.cookies[COOKIE_NAME] != stored


def test_unknown_token_is_replaced(client, found):
    client.cookies.set(COOKIE_NAME, "chosen-by-attacker")
    assert "chosen-by-attacker" not in ask(client).headers["set-cookie"]


def test_expired_session_loses_access(client, found):
    ask(client)
    with SessionLocal() as db:
        db.query(ChatSession).one().expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert client.get("/history").json() == []


def test_saved_card_details_can_be_reloaded(client, found):
    ask(client)
    assert client.get("/recipes/7").json()["steps"] == ["Boil.", "Serve."]


@pytest.mark.parametrize("limiter", ["session_limit", "ip_limit", "ip_daily_limit"])
def test_rate_limits(client, found, monkeypatch, limiter):
    monkeypatch.setattr(main, limiter, limits.RateLimiter(1, 60))
    codes = [ask(client).status_code for _ in range(3)]
    # The first message has no session yet, so the session limit starts one later.
    assert codes == ([200, 200, 429] if limiter == "session_limit" else [200, 429, 429])


def test_daily_budget_stops_calls(client, found):
    found.replies["complexSearch"] = FakeResponse(
        {"results": [RECIPE]}, headers={"X-API-Quota-Request": "1.3", "X-API-Quota-Used": "49"}
    )
    assert ask(client).status_code == 200
    res = ask(client)
    assert res.status_code == 503 and "usage limit" in res.json()["detail"]
    assert len(found.calls) == 1


def test_cache_is_opt_in(found, monkeypatch):
    spoonacular.search_recipes("pasta")
    spoonacular.search_recipes("pasta")
    assert len(found.calls) == 2
    monkeypatch.setattr(spoonacular, "RECIPE_CACHE_SECONDS", 60)
    monkeypatch.setattr(spoonacular, "_cache", {})
    spoonacular.search_recipes("pasta")
    spoonacular.search_recipes(" Pasta ")
    assert len(found.calls) == 3


def test_calls_are_spaced_out(found, monkeypatch):
    waits = []
    monkeypatch.setattr(spoonacular, "MIN_INTERVAL_SECONDS", 1)
    monkeypatch.setattr(spoonacular.time, "sleep", waits.append)
    spoonacular.search_recipes("a")
    spoonacular.search_recipes("b")
    assert waits[0] == 0 and 0.5 < waits[1] <= 1
