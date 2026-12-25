"""Private browser sessions: a random cookie, stored only as a hash."""
import hashlib
import secrets
from datetime import timedelta

from fastapi import Response
from sqlalchemy.orm import Session

from backend.config import COOKIE_SECURE
from db.models import ChatSession, utcnow

COOKIE_NAME = "recipe_session"
LIFETIME = timedelta(days=90)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def find_session(db: Session, token: str | None) -> ChatSession | None:
    if not token:
        return None
    return (
        db.query(ChatSession)
        .filter(ChatSession.token_hash == _hash(token), ChatSession.expires_at > utcnow())
        .one_or_none()
    )


def open_session(db: Session, token: str | None) -> tuple[ChatSession, str]:
    """Return the caller's session, or a new one, valid for 90 days from now."""
    session = find_session(db, token)
    if session is None:
        # Never adopt an unknown token sent by the client.
        token = secrets.token_urlsafe(32)
        session = ChatSession(token_hash=_hash(token))
        db.add(session)
    session.expires_at = utcnow() + LIFETIME
    db.flush()
    return session, token


def set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
    )
