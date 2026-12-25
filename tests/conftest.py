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

from backend import agent, main


class FakeResponse:
    def __init__(self, body=None, status=200):
        self.body, self.status_code = body, status

    def json(self):
        return self.body


class FakeSpoonacular:
    """Replies per endpoint; a reply may be a FakeResponse or an exception."""

    def __init__(self):
        self.replies, self.calls = {}, []

    def get(self, url, params, timeout):
        path = url.rsplit("/", 1)[1]
        self.calls.append(path)
        reply = self.replies[path]
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def spoon(monkeypatch):
    fake = FakeSpoonacular()
    monkeypatch.setattr(requests, "get", fake.get)
    return fake


@pytest.fixture(autouse=True)
def llm(monkeypatch):
    monkeypatch.setattr(agent, "get_llm", lambda: FakeListChatModel(responses=["Try the pasta!"]))


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c
