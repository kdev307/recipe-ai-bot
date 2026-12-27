import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, Float, ForeignKey, Integer, String

from db.database import Base, SessionLocal


def utcnow() -> datetime:
    """Naive UTC, because SQLite does not keep time zones."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Conversation(Base):
    """Chats from before private sessions. Kept, but no longer read or written."""

    __tablename__ = "conversations"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, index=True)
    user_message = Column(String)
    bot_response = Column(String)


class User(Base):
    __tablename__ = "users"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    google_sub = Column(String(255), unique=True, nullable=False)  # Identifies the user.
    email = Column(String)  # Shown in the account menu only.
    name = Column(String)
    preferences = Column(JSON)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    id = Column(Integer, primary_key=True)
    token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    user_id = Column(ForeignKey("users.id"), index=True)  # Set while signed in.
    preferences = Column(JSON)  # {"allergies": [], "exclusions": [], "diets": []}


def chat_title(message: str) -> str:
    title = " ".join(message.split())
    return title if len(title) <= 60 else title[:59].rstrip() + "…"


class Chat(Base):
    """Belongs to an account, or to a browser session when not signed in."""

    __tablename__ = "chats"
    # Random, so an id is never reused by another chat after a delete.
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(ForeignKey("chat_sessions.id"), index=True)
    user_id = Column(ForeignKey("users.id"), index=True)
    title = Column(String(60), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow)


class ChatMessage(Base):
    """One question and its reply."""

    __tablename__ = "chat_messages"
    id = Column(Integer, primary_key=True)
    chat_id = Column(ForeignKey("chats.id"), index=True, nullable=False)
    user_message = Column(String, nullable=False)
    bot_response = Column(String, nullable=False)
    # Library recipes: only id, title and image, as Spoonacular's terms require.
    # AI-written recipes: everything.
    recipes = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class DailyUsage(Base):
    __tablename__ = "daily_usage"
    day = Column(String(10), primary_key=True)  # UTC date, matching Spoonacular's reset
    points = Column(Float, nullable=False, default=0)


__all__ = [
    "Chat",
    "ChatMessage",
    "ChatSession",
    "Conversation",
    "DailyUsage",
    "SessionLocal",
    "User",
    "chat_title",
    "utcnow",
]
