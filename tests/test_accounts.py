"""Google sign-in against a fake Google that signs real ID tokens and checks PKCE."""
import base64
import hashlib
import logging
import time
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx2
import pytest
from fastapi.testclient import TestClient
from joserfc import jwt
from joserfc.jwk import RSAKey

from backend import accounts, config, main
from backend.sessions import COOKIE_NAME
from db.models import Chat, ChatMessage, ChatSession, SessionLocal, User, utcnow
from tests.conftest import FakeResponse
from tests.test_chat import RECIPE, ask

REDIRECT = "http://testserver/auth/google/callback"


class FakeGoogle:
    def __init__(self):
        self.key = RSAKey.generate_key(2048, {"kid": "k1", "use": "sig", "alg": "RS256"})
        self.claims = {}  # Overrides for the next ID token.
        self.signing_key = self.key
        self.send_id_token = True
        self.challenge = self.nonce = None

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("openid-configuration"):
            return httpx2.Response(200, json={
                "issuer": "https://accounts.google.com",
                "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
                "token_endpoint": "https://oauth2.googleapis.com/token",
                "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs",
                "id_token_signing_alg_values_supported": ["RS256"],
            })
        if request.url.path.endswith("certs"):
            return httpx2.Response(200, json={"keys": [self.key.as_dict(private=False)]})
        form = parse_qs(request.content.decode())
        digest = hashlib.sha256(form["code_verifier"][0].encode()).digest()
        if base64.urlsafe_b64encode(digest).decode().rstrip("=") != self.challenge:
            return httpx2.Response(400, json={"error": "invalid_grant"})
        now = int(time.time())
        claims = {
            "iss": "https://accounts.google.com", "aud": "client-id", "sub": "sub-1",
            "email": "cook@example.com", "name": "Cook", "nonce": self.nonce,
            "iat": now, "exp": now + 3600, **self.claims,
        }
        body = {"access_token": "google-access-token", "token_type": "Bearer", "expires_in": 3600}
        if self.send_id_token:
            body["id_token"] = jwt.encode({"alg": "RS256", "kid": "k1"}, claims, self.signing_key)
        return httpx2.Response(200, json=body)


@pytest.fixture(autouse=True)
def google(monkeypatch, spoon):
    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", "client-id")
    monkeypatch.setattr(config, "GOOGLE_CLIENT_SECRET", "google-secret")
    monkeypatch.setattr(config, "GOOGLE_REDIRECT_URL", REDIRECT)
    fake = FakeGoogle()
    client = accounts.google_client(transport=httpx2.MockTransport(fake))
    monkeypatch.setattr(main, "google", client)
    spoon.replies["complexSearch"] = FakeResponse({"results": [RECIPE]})
    for limiter in (main.session_limit, main.ip_limit):
        monkeypatch.setattr(limiter, "limit", 1000)
    return fake


def start(client, google):
    res = client.get("/auth/google", follow_redirects=False)
    query = {k: v[0] for k, v in parse_qs(urlparse(res.headers["location"]).query).items()}
    google.challenge, google.nonce = query["code_challenge"], query["nonce"]
    return query


def finish(client, **params):
    res = client.get("/auth/google/callback", params=params, follow_redirects=False)
    return res.headers["location"].rsplit("=", 1)[1]


def sign_in(client, google, sub="sub-1"):
    google.claims = {"sub": sub}
    query = start(client, google)
    return finish(client, code="one-time-code", state=query["state"])


def user(client):
    return client.get("/me").json()["user"]


def titles(client):
    return [c["title"] for c in client.get("/chats").json()]


@pytest.fixture
def other():
    with TestClient(main.app) as c:
        yield c


def test_request_uses_state_nonce_pkce_and_minimal_scope(client, google):
    query = start(client, google)
    assert query["scope"] == "openid email profile"
    assert query["code_challenge_method"] == "S256"
    assert query["state"] and query["nonce"] and query["redirect_uri"] == REDIRECT


def test_button_is_hidden_when_not_configured(client, monkeypatch):
    assert client.get("/me").json() == {"user": None, "sign_in_available": True}
    monkeypatch.setattr(main, "google", None)
    assert client.get("/me").json()["sign_in_available"] is False
    assert client.get("/auth/google").status_code == 404
    monkeypatch.setattr(config, "GOOGLE_REDIRECT_URL", None)
    assert not accounts.is_available()


def test_sign_in_moves_chats_once_and_changes_the_session(client, google, plan):
    plan("search", allergies=["peanuts"])
    chat_id = ask(client, "pasta").chat_id
    before = client.cookies[COOKIE_NAME]
    assert sign_in(client, google) == "ok"
    assert user(client) == {"name": "Cook", "email": "cook@example.com"}
    assert client.cookies[COOKIE_NAME] != before
    assert titles(client) == ["pasta"]
    assert sign_in(client, google) == "ok"  # Again: nothing is duplicated.
    assert titles(client) == ["pasta"]
    with SessionLocal() as db:
        assert db.query(User).count() == db.query(Chat).count() == 1
        assert db.query(ChatMessage).count() == 1
        assert "google-access-token" not in str([vars(u) for u in db.query(User)])
    with TestClient(main.app, cookies={COOKIE_NAME: before}) as stale:
        assert stale.get("/chats").json() == []
        assert stale.get(f"/chats/{chat_id}").status_code == 404


def test_limits_are_combined_and_shared_between_devices(client, other, google, plan):
    plan("search", allergies=["peanuts"], diets=["vegan"])
    ask(client, "laptop")
    sign_in(client, google)
    plan("search", allergies=["eggs"], exclusions=["onions"])
    ask(other, "phone")
    sign_in(other, google)
    expected = {"allergies": ["peanut", "egg"], "exclusions": ["onion"], "diets": ["vegan"]}
    for device in (client, other):
        assert device.get("/preferences").json() == expected
        assert sorted(titles(device)) == ["laptop", "phone"]
    other.delete("/preferences", params={"kind": "exclusions", "value": "onion"})
    assert client.get("/preferences").json()["exclusions"] == []


def test_new_limits_in_a_signed_in_chat_are_saved_to_the_account(client, other, google, plan):
    sign_in(client, google)
    plan("answer", allergies=["sesame"])
    ask(client)
    sign_in(other, google)
    assert other.get("/preferences").json()["allergies"] == ["sesame"]


def test_users_cannot_reach_each_others_chats(client, other, google):
    sign_in(client, google, "sub-1")
    chat_id = ask(client).chat_id
    sign_in(other, google, "sub-2")
    assert titles(other) == []
    assert other.get(f"/chats/{chat_id}").status_code == 404
    assert other.delete(f"/chats/{chat_id}").status_code == 404
    assert other.get("/recipes/7").status_code == 404
    assert ask(other, "hi", chat_id=chat_id).status_code == 404
    assert titles(client) == ["pasta"]


def test_same_email_with_another_sub_is_another_user(client, other, google):
    sign_in(client, google, "sub-1")
    ask(client)
    sign_in(other, google, "sub-2")
    assert user(other)["email"] == user(client)["email"] and titles(other) == []


def test_cancelled_sign_in_changes_nothing(client, google):
    ask(client)
    query = start(client, google)
    assert finish(client, error="access_denied", state=query["state"]) == "cancelled"
    assert user(client) is None and titles(client) == ["pasta"]


def test_invalid_state_is_rejected(client, other, google):
    query = start(client, google)
    assert finish(client, code="one-time-code", state="wrong") == "failed"
    assert finish(client, code="one-time-code") == "failed"
    start(other, google)  # A state issued to one browser must not work in another.
    assert finish(other, code="one-time-code", state=query["state"]) == "failed"
    assert user(client) is None and user(other) is None


def test_state_cannot_be_reused(client, google):
    query = start(client, google)
    assert finish(client, code="one-time-code", state=query["state"]) == "ok"
    assert finish(client, code="one-time-code", state=query["state"]) == "failed"


@pytest.mark.parametrize(
    "claims",
    [
        {"nonce": "wrong"}, {"aud": "another-app"}, {"iss": "https://evil.example"},
        {"exp": 1000, "iat": 900}, {"sub": ""},
    ],
)
def test_bad_id_tokens_are_rejected(client, google, claims):
    query = start(client, google)
    google.claims = claims
    assert finish(client, code="one-time-code", state=query["state"]) == "failed"
    assert user(client) is None


def test_forged_missing_or_unverifiable_identity_is_rejected(client, google):
    query = start(client, google)
    google.signing_key = RSAKey.generate_key(2048, {"kid": "k1"})
    assert finish(client, code="one-time-code", state=query["state"]) == "failed"
    google.signing_key, google.send_id_token = google.key, False
    query = start(client, google)
    assert finish(client, code="one-time-code", state=query["state"]) == "failed"
    google.send_id_token = True
    query = start(client, google)
    google.challenge = "another-challenge"  # PKCE mismatch
    assert finish(client, code="one-time-code", state=query["state"]) == "failed"
    assert user(client) is None


def test_sign_out_starts_an_empty_session(client, google, plan):
    plan("search", allergies=["peanuts"])
    ask(client)
    sign_in(client, google)
    signed_in = client.cookies[COOKIE_NAME]
    assert client.post("/auth/sign-out").status_code == 200
    assert user(client) is None and titles(client) == []
    assert not any(client.get("/preferences").json().values())
    with TestClient(main.app, cookies={COOKIE_NAME: signed_in}) as stale:
        assert user(stale) is None and titles(stale) == []
    sign_in(client, google)
    assert titles(client) == ["pasta"]


def test_account_deletion_removes_everything_everywhere(client, other, google, plan):
    plan("search", allergies=["peanuts"])
    ask(client)
    assert client.delete("/account").status_code == 401  # Not signed in.
    sign_in(client, google, "sub-1")
    sign_in(other, google, "sub-1")
    with TestClient(main.app) as bystander:
        ask(bystander, "unrelated")
        assert client.delete("/account").status_code == 200
        for device in (client, other):
            assert user(device) is None and titles(device) == []
        assert titles(bystander) == ["unrelated"]
    with SessionLocal() as db:
        assert db.query(User).count() == 0
        assert db.query(Chat).count() == db.query(ChatMessage).count() == 1
        assert db.query(ChatSession).filter(ChatSession.user_id.isnot(None)).count() == 0
    sign_in(client, google, "sub-1")
    assert titles(client) == [] and not any(client.get("/preferences").json().values())


@pytest.mark.parametrize("signed_in", [False, True])
def test_chats_expire_after_90_days(client, google, signed_in):
    if signed_in:
        sign_in(client, google)
    chat_id = ask(client).chat_id
    with SessionLocal() as db:
        db.get(Chat, chat_id).updated_at = utcnow() - timedelta(days=91)
        db.commit()
    assert titles(client) == []
    assert client.get(f"/chats/{chat_id}").status_code == 404


def test_reply_finishing_after_sign_in_is_kept(client, google, monkeypatch):
    def signs_in_meanwhile(message, history, preferences, save, emit):
        assert sign_in(client, google) == "ok"
        save({"allergies": ["peanuts"]})
        return {"text": "late reply", "recipes": []}

    chat_id = ask(client).chat_id
    monkeypatch.setattr(main, "run_agent", signs_in_meanwhile)
    ask(client, "slow")
    with SessionLocal() as db:
        account = db.query(User).one()
        assert account.preferences["allergies"] == ["peanut"]
        assert db.get(Chat, chat_id).user_id == account.id
        assert [m.bot_response for m in db.query(ChatMessage)][-1] == "late reply"


@pytest.mark.parametrize("delete", [False, True])
def test_chat_started_during_sign_in_never_reaches_another_session(client, google, delete):
    sign_in(client, google)
    with SessionLocal() as db:
        db.add(Chat(id="stray", title="stray", session_id=db.query(ChatSession).one().id))
        db.add(ChatMessage(chat_id="stray", user_message="q", bot_response="a", recipes=[]))
        db.commit()
    client.delete("/account") if delete else client.post("/auth/sign-out")
    assert titles(client) == []
    sign_in(client, google)
    assert titles(client) == ([] if delete else ["stray"])


def test_sign_in_code_stays_out_of_the_access_log():
    record = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1", "GET", "/auth/google/callback?code=one-time-code&state=s", "1.1", 303), None,
    )
    accounts.HideSignInCode().filter(record)
    assert "one-time-code" not in record.getMessage()
