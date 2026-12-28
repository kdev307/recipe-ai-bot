import os
import tempfile

# Set before the app is imported, so tests never touch real keys or the real database.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["GROQ_API_KEY"] = "test-groq-key"
os.environ["SPOONACULAR_API_KEY"] = "test-spoon-key"

import pytest
import requests
from fastapi.testclient import TestClient
from langchain_core.language_models import FakeListChatModel

from backend import agent, main, spoonacular
from db.database import Base, engine


class FakeResponse:
    def __init__(self, body=None, status=200, headers=None):
        self.body, self.status_code, self.headers = body, status, headers or {}

    def json(self):
        return self.body


class FakeSpoonacular:
    """Replies per endpoint; a reply may be a FakeResponse or an exception."""

    def __init__(self):
        self.replies, self.calls, self.params = {}, [], []

    def get(self, url, params, headers, timeout, allow_redirects):
        path = url.split("/recipes/", 1)[1]
        self.calls.append(path)
        self.params.append(params)
        self.headers = headers
        reply = self.replies[path]
        if isinstance(reply, list):  # One reply per call.
            reply = reply.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def spoon(monkeypatch):
    fake = FakeSpoonacular()
    monkeypatch.setattr(requests, "get", fake.get)
    return fake


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.setattr(spoonacular, "MIN_INTERVAL_SECONDS", 0)
    monkeypatch.setattr(spoonacular, "_next_call", 0.0)
    for limiter in (main.session_limit, main.ip_limit, main.ip_daily_limit):
        limiter.reset()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


@pytest.fixture
def plan(monkeypatch):
    """Choose the planner's decision and record the history it was given."""
    seen = []

    def set_plan(action="search", query="", recipe_id=0, **stated):
        def fake(message, history):
            seen.append(history)
            return agent.Plan(
                action=action,
                query=query or message,
                recipe_id=recipe_id,
                **{
                    "ingredients": [], "allergies": [], "exclusions": [], "diets": [],
                    "max_minutes": 0, **stated,
                },
            )

        monkeypatch.setattr(agent, "ask_planner", fake)
        return seen

    set_plan()
    return set_plan


@pytest.fixture(autouse=True)
def llm(monkeypatch, plan):
    monkeypatch.setattr(agent, "get_llm", lambda: FakeListChatModel(responses=["Try the pasta!"]))


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c
