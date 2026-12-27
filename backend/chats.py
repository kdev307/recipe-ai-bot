"""Chats, their messages and the owner's saved limits. Every lookup is limited to the owner."""
import threading

from sqlalchemy import and_, false
from sqlalchemy.orm import Session

from backend import preferences as prefs
from backend.sessions import LIFETIME
from db.models import Chat, ChatMessage, ChatSession, SessionLocal, User, chat_title, utcnow

MEMORY_MESSAGES = 5

_preferences_lock = threading.Lock()


def _owned_by(session: ChatSession | None):
    if session is None:
        return false()
    owner = Chat.user_id == session.user_id if session.user_id else Chat.session_id == session.id
    return and_(owner, Chat.updated_at > utcnow() - LIFETIME)


def find(db: Session, session: ChatSession | None, chat_id: str | None) -> Chat | None:
    if not chat_id:
        return None
    return db.query(Chat).filter(Chat.id == chat_id, _owned_by(session)).one_or_none()


def create(db: Session, session: ChatSession, message: str) -> Chat:
    owner = {"user_id": session.user_id} if session.user_id else {"session_id": session.id}
    chat = Chat(**owner, title=chat_title(message))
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


def _owner(db: Session, owned: ChatSession | Chat) -> User | ChatSession:
    """Whoever holds the saved limits for a session or chat."""
    if owned.user_id:
        return db.get(User, owned.user_id)
    return owned if isinstance(owned, ChatSession) else db.get(ChatSession, owned.session_id)


def preferences_of(db: Session, session: ChatSession | None) -> dict:
    return prefs.merge(_owner(db, session).preferences if session else None)


def move_to_account(db: Session, session: ChatSession, user: User) -> None:
    """Moving, not copying, so signing in again can't duplicate anything."""
    with _preferences_lock:
        db.query(Chat).filter(Chat.session_id == session.id).update(
            {Chat.user_id: user.id, Chat.session_id: None}
        )
        db.refresh(session)
        user.preferences = prefs.merge(user.preferences, session.preferences)
        session.preferences = None
        session.user_id = user.id
        db.commit()


def add_preferences(chat_id: str, new: dict) -> dict:
    """Combine new limits with the saved ones, so two chats at once can't lose an allergy."""
    with _preferences_lock, SessionLocal() as db:
        chat = db.get(Chat, chat_id)
        if chat is None:
            return prefs.merge(new)
        owner = _owner(db, chat)
        owner.preferences = prefs.merge(owner.preferences, new)
        db.commit()
        return owner.preferences


def clear_preferences(
    db: Session, session: ChatSession | None, kind: str | None, value: str | None
) -> dict:
    if session is None:
        return prefs.empty()
    with _preferences_lock:
        owner = _owner(db, session)
        db.refresh(owner)
        saved = prefs.merge(owner.preferences) if kind else prefs.empty()
        if kind:
            saved[kind] = [v for v in saved[kind] if v != value]
        owner.preferences = saved
        db.commit()
    return saved
