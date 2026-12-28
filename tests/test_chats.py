"""Separate chats, streaming, similar recipes and the database upgrade."""
import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models import FakeListChatModel
from sqlalchemy import inspect, text

from backend import agent, main
from backend.limits import record_usage
from db import migrate as migration
from db.database import engine
from db.models import ChatMessage, ChatSession, SessionLocal
from tests.conftest import FakeResponse
from tests.test_chat import RECIPE, ask, messages
from tests.test_limits_in_chat import NO_LIST, SATAY


@pytest.fixture(autouse=True)
def search_results(spoon):
    spoon.replies = {
        "complexSearch": FakeResponse({"results": [RECIPE]}),
        "7/similar": FakeResponse([{"id": 7}, {"id": 8}, {"id": 9}]),
        "informationBulk": FakeResponse([RECIPE, SATAY, NO_LIST]),
    }


def titles(client):
    return [c["title"] for c in client.get("/chats").json()]


def test_chats_can_be_started_listed_and_deleted(client):
    first = ask(client, "pasta").chat_id
    second = ask(client, "rice", chat_id=None).chat_id
    assert first != second and titles(client) == ["rice", "pasta"]
    ask(client, "more pasta", chat_id=first)
    assert titles(client) == ["pasta", "rice"]
    assert client.delete(f"/chats/{first}").status_code == 204
    assert titles(client) == ["rice"]
    assert client.get(f"/chats/{first}").status_code == 404
    with SessionLocal() as db:
        assert db.query(ChatMessage).filter_by(chat_id=first).count() == 0


def test_follow_ups_only_see_their_own_chat(client, plan):
    ask(client, "pasta")
    seen = plan("recipe", recipe_id=7)
    body = ask(client, "the first one", chat_id=None).json()["response"]
    assert seen[-1] == [] and "Which recipe do you mean?" in body["text"]


def test_another_session_cannot_reach_a_chat(client):
    chat_id = ask(client).chat_id
    with TestClient(main.app) as other:
        ask(other)
        assert other.get(f"/chats/{chat_id}").status_code == 404
        assert other.delete(f"/chats/{chat_id}").status_code == 404
        assert ask(other, "hi", chat_id=chat_id).status_code == 404
    with TestClient(main.app) as stranger:
        assert stranger.get("/chats").json() == []
        assert stranger.delete(f"/chats/{chat_id}").status_code == 404
    assert len(messages(client)) == 1


def test_recipes_arrive_before_text_and_message_is_saved_once(client, monkeypatch):
    reply = "Try <b>pasta</b> &amp; peas tonight, because it is quick and everyone here likes it."
    monkeypatch.setattr(agent, "get_llm", lambda: FakeListChatModel(responses=[reply]))
    events = ask(client).events
    assert [e["type"] for e in events[:3]] == ["chat", "recipes", "text"]
    assert events[-1] == {
        "type": "done",
        "text": "Try pasta & peas tonight, because it is quick and everyone here likes it.",
    }
    partial = [e["text"] for e in events if e["type"] == "text"]
    assert len(partial) > 1 and all(events[-1]["text"].startswith(t) for t in partial)
    assert len(messages(client)) == 1


def test_failed_message_is_not_saved_or_listed(client, spoon):
    spoon.replies["complexSearch"] = FakeResponse(status=401)
    failed = ask(client)
    assert failed.status_code == 503 and titles(client) == []
    spoon.replies["complexSearch"] = FakeResponse({"results": [RECIPE]})
    assert ask(client).chat_id == failed.chat_id and len(messages(client)) == 1


def test_chat_deleted_while_replying_stays_deleted(client, monkeypatch):
    def deleted_meanwhile(message, history, preferences, save, emit):
        chat_id = client.get("/chats").json()[0]["id"]
        client.delete(f"/chats/{chat_id}")
        assert save({"allergies": ["peanuts"]})["allergies"] == ["peanut"]
        return {"text": "late", "recipes": []}

    ask(client)
    monkeypatch.setattr(main, "run_agent", deleted_meanwhile)
    assert ask(client).status_code == 200
    assert titles(client) == []


def test_similar_recipes_respect_limits_and_budget(client, spoon, plan):
    ask(client)
    assert [r["id"] for r in client.get("/recipes/7/similar").json()] == [7, 8, 9]
    plan("answer", allergies=["peanuts"])
    ask(client)
    assert [r["id"] for r in client.get("/recipes/7/similar").json()] == [7]
    calls = len(spoon.calls)
    assert client.get("/recipes/8/similar").status_code == 404
    assert client.get("/recipes/-5/similar").status_code == 422
    record_usage(100)  # The budget is shared with searches.
    assert client.get("/recipes/7/similar").status_code == 503
    assert len(spoon.calls) == calls


OLD_TURNS = """CREATE TABLE chat_turns (
    id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES chat_sessions (id),
    user_message VARCHAR NOT NULL, bot_response VARCHAR NOT NULL,
    recipes JSON NOT NULL, created_at DATETIME NOT NULL)"""


@pytest.fixture
def old_database():
    """Phase 2's tables, with two sessions' messages."""
    recipes = json.dumps([{"id": 7, "title": "Pasta", "image": None}])
    with engine.begin() as db:
        for table in ("chat_messages", "chats", "chat_sessions"):
            db.execute(text(f"DROP TABLE {table}"))
        db.execute(text(
            "CREATE TABLE chat_sessions (id INTEGER PRIMARY KEY,"
            " token_hash VARCHAR(64) NOT NULL UNIQUE, expires_at DATETIME NOT NULL)"
        ))
        db.execute(text(OLD_TURNS))
        for sid in (1, 2):
            db.execute(
                text("INSERT INTO chat_sessions VALUES (:i, :h, '2099-01-01 00:00:00.000000')"),
                {"i": sid, "h": f"hash{sid}"},
            )
        for sid, message in ((1, "one"), (2, "other"), (1, "two")):
            db.execute(
                text(
                    "INSERT INTO chat_turns (session_id, user_message, bot_response, recipes,"
                    " created_at) VALUES (:s, :m, 'reply', :r, '2026-12-25 10:00:00.000000')"
                ),
                {"s": sid, "m": message, "r": recipes},
            )


def stored():
    with SessionLocal() as db:
        return [
            (s.token_hash, [m.user_message for m in main.chats.messages_for(db, c.id)], c.title)
            for s in db.query(ChatSession).order_by(ChatSession.id)
            for c in main.chats.listed(db, s)
        ]


def test_upgrade_puts_existing_messages_into_one_chat_each(old_database):
    for _ in range(2):  # Running it again changes nothing.
        migration.migrate()
        assert stored() == [("hash1", ["one", "two"], "one"), ("hash2", ["other"], "other")]
    assert not inspect(engine).has_table("chat_turns")
    with SessionLocal() as db:
        assert db.query(ChatMessage).first().recipes[0]["title"] == "Pasta"


def test_interrupted_upgrade_loses_nothing(old_database, monkeypatch):
    def crash(_):
        raise RuntimeError("power cut")

    with monkeypatch.context() as patch:
        patch.setattr("sqlalchemy.Table.drop", lambda *_: crash(None))
        with pytest.raises(RuntimeError):
            migration.migrate()
    migration.migrate()
    assert stored() == [("hash1", ["one", "two"], "one"), ("hash2", ["other"], "other")]
