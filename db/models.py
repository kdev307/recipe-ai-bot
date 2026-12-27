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


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    id = Column(Integer, primary_key=True)
    token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    preferences = Column(JSON)  # {"allergies": [], "exclusions": [], "diets": []}


class ChatTurn(Base):
    __tablename__ = "chat_turns"
    id = Column(Integer, primary_key=True)
    session_id = Column(ForeignKey("chat_sessions.id"), index=True, nullable=False)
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


__all__ = ["ChatSession", "ChatTurn", "Conversation", "DailyUsage", "SessionLocal", "utcnow"]
