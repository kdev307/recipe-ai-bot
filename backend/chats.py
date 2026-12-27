"""Chats, their messages and the owner's saved limits. Every lookup is limited to the owner."""
import threading

from sqlalchemy import false
from sqlalchemy.orm import Session

from backend import preferences as prefs
from db.models import Chat, ChatMessage, ChatSession, SessionLocal, chat_title, utcnow

MEMORY_MESSAGES = 5

_preferences_lock = threading.Lock()


def _owned_by(session: ChatSession | None):
    return false() if session is None else Chat.session_id == session.id


def find(db: Session, session: ChatSession | None, chat_id: str | None) -> Chat | None:
    if not chat_id:
        return None
    return db.query(Chat).filter(Chat.id == chat_id, _owned_by(session)).one_or_none()


def create(db: Session, session: ChatSession, message: str) -> Chat:
    chat = Chat(session_id=session.id, title=chat_title(message))
    db.add(chat)
    db.flush()
    return chat


def listed(db: Session, session: ChatSession | None) -> list[Chat]:
    """Newest first, without chats whose first message failed."""
    has_messages = db.query(ChatMessage.id).filter(ChatMessage.chat_id == Chat.id).exists()
    return (
        db.query(Chat)
        .filter(_owned_by(session), has_messages)
        .order_by(Chat.updated_at.desc())
        .all()
    )


def delete(db: Session, chat_ids: list[str]) -> None:
    db.query(ChatMessage).filter(ChatMessage.chat_id.in_(chat_ids)).delete()
    db.query(Chat).filter(Chat.id.in_(chat_ids)).delete()


def memory(db: Session, chat_id: str) -> list[dict]:
    """The latest messages, oldest first, for understanding follow-ups."""
    latest = (
        db.query(ChatMessage)
        .filter(ChatMessage.chat_id == chat_id)
        .order_by(ChatMessage.id.desc())
        .limit(MEMORY_MESSAGES)
    )
    return [
        {"user_message": m.user_message, "bot_response": m.bot_response, "recipes": m.recipes}
        for m in reversed(latest.all())
    ]


def messages_for(db: Session, chat_id: str) -> list[ChatMessage]:
    return (
        db.query(ChatMessage)
        .filter(ChatMessage.chat_id == chat_id)
        .order_by(ChatMessage.id)
        .all()
    )


def messages_for_display(db: Session, chat_id: str, preferences: dict) -> list[dict]:
    return [
        {
            "id": m.id,
            "user_message": m.user_message,
            "bot_response": m.bot_response,
            "recipes": [_for_display(r, preferences) for r in m.recipes],
        }
        for m in messages_for(db, chat_id)
    ]


def _for_display(recipe: dict, preferences: dict) -> dict:
    """Saved cards are checked again, because limits may be newer than the chat."""
    check = prefs.find_conflict if recipe.get("aiWritten") else prefs.find_title_conflict
    conflict = check(recipe, preferences)
    if conflict is None:
        return recipe
    return {"id": recipe["id"], "title": recipe["title"], "image": None, "conflict": conflict}


def _saved_recipe(recipe: dict) -> dict:
    """AI-written recipes are ours to keep. Spoonacular allows only id, title and image."""
    if recipe.get("aiWritten"):
        return recipe
    return {key: recipe[key] for key in ("id", "title", "image")}


def save_message(chat_id: str, message: str, reply: str, recipes: list[dict]) -> None:
    with SessionLocal() as db:
        chat = db.get(Chat, chat_id)
        if chat is None:  # Deleted while the reply was being written.
            return
        db.add(
            ChatMessage(
                chat_id=chat_id,
                user_message=message,
                bot_response=reply,
                recipes=[_saved_recipe(r) for r in recipes],
            )
        )
        chat.updated_at = utcnow()
        db.commit()


def has_recipe(db: Session, session: ChatSession | None, recipe_id: int) -> bool:
    saved = db.query(ChatMessage.recipes).join(Chat).filter(_owned_by(session))
    return any(r["id"] == recipe_id for (recipes,) in saved for r in recipes)


def preferences_of(session: ChatSession | None) -> dict:
    return prefs.merge(session.preferences if session else None)


def add_preferences(chat_id: str, new: dict) -> dict:
    """Combine new limits with the saved ones, so two chats at once can't lose an allergy."""
    with _preferences_lock, SessionLocal() as db:
        chat = db.get(Chat, chat_id)
        if chat is None:
            return prefs.merge(new)
        owner = db.get(ChatSession, chat.session_id)
        owner.preferences = prefs.merge(owner.preferences, new)
        db.commit()
        return owner.preferences


def clear_preferences(
    db: Session, session: ChatSession | None, kind: str | None, value: str | None
) -> dict:
    if session is None:
        return prefs.empty()
    with _preferences_lock:
        db.refresh(session)
        saved = preferences_of(session) if kind else prefs.empty()
        if kind:
            saved[kind] = [v for v in saved[kind] if v != value]
        session.preferences = saved
        db.commit()
    return saved
