"""Optional Google sign-in: accounts, moving data into them, sign-out and deletion."""
import hashlib
import hmac
import logging
import secrets

from authlib.integrations.starlette_client import OAuth
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend import chats, config
from backend.sessions import find_session, new_session, open_session, rotate
from db.models import Chat, ChatSession, User

GOOGLE_METADATA_URL = "https://accounts.google.com/.well-known/openid-configuration"
CALLBACK_PATH = "/auth/google/callback"


def is_available() -> bool:
    return bool(
        config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET and config.GOOGLE_REDIRECT_URL
    )


def state_secret() -> str:
    """Signs the short-lived cookie that holds state, nonce and the PKCE verifier."""
    if not config.GOOGLE_CLIENT_SECRET:
        return secrets.token_urlsafe(32)
    key = config.GOOGLE_CLIENT_SECRET.encode()
    return hmac.new(key, b"recipeai sign-in state", hashlib.sha256).hexdigest()


def google_client(**client_options):
    """Authlib creates and checks state, nonce and PKCE, and validates the ID token."""
    return OAuth().register(
        "google",
        client_id=config.GOOGLE_CLIENT_ID,
        client_secret=config.GOOGLE_CLIENT_SECRET,
        server_metadata_url=GOOGLE_METADATA_URL,
        authorize_params={"prompt": "select_account"},
        client_kwargs={
            "scope": "openid email profile",
            "code_challenge_method": "S256",
            "timeout": 10,
            **client_options,
        },
    )


class HideSignInCode(logging.Filter):
    """Keep Google's one-time code out of the access log."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                CALLBACK_PATH if isinstance(a, str) and a.startswith(CALLBACK_PATH) else a
                for a in record.args
            )
        return True


def _find_or_create(db: Session, sub: str) -> User:
    user = db.query(User).filter(User.google_sub == sub).one_or_none()
    if user is None:
        user = User(google_sub=sub)
        try:
            with db.begin_nested():
                db.add(user)
        except IntegrityError:  # Signed in on two devices at the same moment.
            user = db.query(User).filter(User.google_sub == sub).one()
    return user


def sign_in(db: Session, token: str | None, claims: dict) -> str:
    """Move this browser's data into the account and return a new session token."""
    user = _find_or_create(db, claims["sub"])
    user.email, user.name = claims.get("email"), claims.get("name")
    session, _ = open_session(db, token)
    chats.move_to_account(db, session, user)
    new_token = rotate(session)
    db.commit()
    return new_token


def sign_out(db: Session, token: str | None) -> str:
    session = find_session(db, token)
    if session and session.user_id:
        # Catches a chat started while sign-in was finishing. Session ids can be reused.
        db.query(Chat).filter(Chat.session_id == session.id).update(
            {Chat.user_id: session.user_id, Chat.session_id: None}
        )
        db.delete(session)
        db.flush()
    elif session:
        return token  # Not signed in, so there is nothing to end.
    _, new_token = new_session(db)
    db.commit()
    return new_token


def delete_account(db: Session, session: ChatSession) -> str:
    """Delete the account with its chats, limits and sessions on every device."""
    user_id = session.user_id
    sessions = select(ChatSession.id).where(ChatSession.user_id == user_id)
    owned = or_(Chat.user_id == user_id, Chat.session_id.in_(sessions))
    chats.delete(db, [c.id for c in db.query(Chat.id).filter(owned)])
    db.query(ChatSession).filter(ChatSession.user_id == user_id).delete()
    db.query(User).filter(User.id == user_id).delete()
    _, new_token = new_session(db)
    db.commit()
    return new_token
