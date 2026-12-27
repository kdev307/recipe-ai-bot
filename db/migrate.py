"""Bring the database up to date. Safe to run every time the app starts."""
from sqlalchemy import inspect, text

import db.models  # noqa: F401  (registers the models)
from db.database import Base, engine


def _add_column(connection, table: str, column: str, kind: str) -> None:
    if column not in {c["name"] for c in inspect(connection).get_columns(table)}:
        connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {kind}"))


def migrate() -> None:
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        _add_column(connection, "chat_sessions", "preferences", "JSON")
