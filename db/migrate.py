"""Bring the database up to date. Safe to run every time the app starts."""
import uuid

from sqlalchemy import MetaData, Table, inspect, select, text

from db.database import Base, engine
from db.models import Chat, ChatMessage, chat_title


def _add_column(connection, table: str, column: str, kind: str) -> None:
    if column not in {c["name"] for c in inspect(connection).get_columns(table)}:
        connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {kind}"))


def _move_turns_into_chats(connection) -> None:
    """Before separate chats, each session had one conversation. Make it that session's first chat."""
    if not inspect(connection).has_table("chat_turns"):
        return
    turns = Table("chat_turns", MetaData(), autoload_with=connection)
    chats: dict[int, str] = {}
    for turn in connection.execute(select(turns).order_by(turns.c.id)).mappings().all():
        session_id = turn["session_id"]
        if session_id not in chats:
            chats[session_id] = str(uuid.uuid4())
            connection.execute(
                Chat.__table__.insert().values(
                    id=chats[session_id],
                    session_id=session_id,
                    title=chat_title(turn["user_message"]),
                    created_at=turn["created_at"],
                    updated_at=turn["created_at"],
                )
            )
        connection.execute(
            ChatMessage.__table__.insert().values(
                chat_id=chats[session_id],
                user_message=turn["user_message"],
                bot_response=turn["bot_response"],
                recipes=turn["recipes"],
                created_at=turn["created_at"],
            )
        )
        connection.execute(
            Chat.__table__.update()
            .where(Chat.__table__.c.id == chats[session_id])
            .values(updated_at=turn["created_at"])
        )
    # Same transaction as the copy. Keeping it would leave messages that deleting a chat misses.
    turns.drop(connection)


def migrate() -> None:
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        _add_column(connection, "chat_sessions", "preferences", "JSON")
        _add_column(connection, "chat_sessions", "user_id", "VARCHAR(36)")
        _add_column(connection, "chats", "user_id", "VARCHAR(36)")
        _move_turns_into_chats(connection)
