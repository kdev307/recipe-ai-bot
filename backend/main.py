import logging
import threading
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Cookie, FastAPI, HTTPException, Path, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints
from sqlalchemy.exc import SQLAlchemyError

from backend import config
from backend import preferences as prefs
from backend.agent import AssistantBusyError, PlanningError, run_agent
from backend.limits import RateLimiter
from backend.sessions import COOKIE_NAME, find_session, open_session, set_cookie
from backend.spoonacular import RecipeServiceError, get_recipe
from db.migrate import migrate
from db.models import ChatSession, ChatTurn, SessionLocal

logger = logging.getLogger(__name__)

MEMORY_TURNS = 5
HISTORY_TURNS = 100

session_limit = RateLimiter(config.SESSION_REQUESTS_PER_MINUTE, 60)
ip_limit = RateLimiter(config.IP_REQUESTS_PER_MINUTE, 60)
ip_daily_limit = RateLimiter(config.IP_REQUESTS_PER_DAY, 86_400)

SessionToken = Annotated[str | None, Cookie(alias=COOKIE_NAME)]


@asynccontextmanager
async def lifespan(_: FastAPI):
    migrate()
    yield


app = FastAPI(title="RecipeAI", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]


class TurnResponse(BaseModel):
    id: int
    user_message: str
    bot_response: str
    recipes: list[dict]


def check_limits(request: Request, session_id: int | None) -> None:
    ip = request.client.host if request.client else "unknown"
    if session_id is not None and not session_limit.allow(str(session_id)):
        raise HTTPException(429, "You're sending messages too quickly. Please wait a minute.")
    if not ip_limit.allow(ip):
        raise HTTPException(429, "Too many requests. Please wait a minute.")
    if not ip_daily_limit.allow(ip):
        raise HTTPException(429, "You've reached today's limit. Please come back tomorrow.")


def saved_recipe(recipe: dict) -> dict:
    """AI-written recipes are ours to keep. Spoonacular allows only id, title and image."""
    if recipe.get("aiWritten"):
        return recipe
    return {key: recipe[key] for key in ("id", "title", "image")}


def load_turns(db, session_id: int, count: int) -> list[ChatTurn]:
    turns = (
        db.query(ChatTurn)
        .filter(ChatTurn.session_id == session_id)
        .order_by(ChatTurn.id.desc())
        .limit(count)
        .all()
    )
    return turns[::-1]


@app.get("/")
def root():
    return {"message": "Chatbot API is running"}


_preferences_lock = threading.Lock()


def add_preferences(session_id: int, new: dict) -> dict:
    """Combine new limits with the saved ones, so two chats at once can't lose an allergy."""
    with _preferences_lock, SessionLocal() as db:
        session = db.get(ChatSession, session_id)
        session.preferences = prefs.merge(session.preferences, new)
        db.commit()
        return session.preferences


def for_display(recipe: dict, preferences: dict) -> dict:
    """Saved cards are checked again, because limits may be newer than the chat."""
    check = prefs.find_conflict if recipe.get("aiWritten") else prefs.find_title_conflict
    conflict = check(recipe, preferences)
    if conflict is None:
        return recipe
    return {"id": recipe["id"], "title": recipe["title"], "image": None, "conflict": conflict}


# Plain `def`: FastAPI runs it in a worker thread, so a slow chat can't block others.
@app.post("/chat")
def chat(body: ChatRequest, request: Request, response: Response, token: SessionToken = None):
    with SessionLocal() as db:
        existing = find_session(db, token)
        check_limits(request, existing.id if existing else None)
        # Opened before searching, so stated allergies are kept even if the search fails.
        session, token = open_session(db, token)
        db.commit()
        session_id, preferences = session.id, session.preferences
        history = [
            {
                "user_message": t.user_message,
                "bot_response": t.bot_response,
                "recipes": t.recipes,
            }
            for t in load_turns(db, session_id, MEMORY_TURNS)
        ]

    try:
        result = run_agent(
            body.message, history, preferences, lambda new: add_preferences(session_id, new)
        )
    except (RecipeServiceError, AssistantBusyError, PlanningError) as exc:
        return error_with_cookie(503, str(exc), token)
    except Exception:
        logger.exception("Chat failed")
        return error_with_cookie(500, "Something went wrong. Please try again.", token)

    try:
        with SessionLocal() as db:
            db.add(
                ChatTurn(
                    session_id=session_id,
                    user_message=body.message,
                    bot_response=result["text"],
                    recipes=[saved_recipe(r) for r in result["recipes"]],
                )
            )
            db.commit()
    except SQLAlchemyError:
        # The user still gets their answer; only the history entry is lost.
        logger.exception("Could not save chat")
    set_cookie(response, token)
    return {"response": result}


def error_with_cookie(status: int, detail: str, token: str) -> JSONResponse:
    response = JSONResponse({"detail": detail}, status_code=status)
    set_cookie(response, token)
    return response


@app.get("/history", response_model=list[TurnResponse])
def history(token: SessionToken = None):
    with SessionLocal() as db:
        session = find_session(db, token)
        if session is None:
            return []
        preferences = prefs.merge(session.preferences)
        return [
            TurnResponse(
                id=t.id,
                user_message=t.user_message,
                bot_response=t.bot_response,
                recipes=[for_display(r, preferences) for r in t.recipes],
            )
            for t in load_turns(db, session.id, HISTORY_TURNS)
        ]


@app.get("/preferences")
def get_preferences(token: SessionToken = None):
    with SessionLocal() as db:
        session = find_session(db, token)
        return prefs.merge(session.preferences if session else None)


@app.delete("/preferences")
def clear_preferences(
    kind: Literal["allergies", "exclusions", "diets"] | None = None,
    value: str | None = None,
    token: SessionToken = None,
):
    """Clear one saved limit, or all of them when no kind is given."""
    with _preferences_lock, SessionLocal() as db:
        session = find_session(db, token)
        if session is None:
            return prefs.empty()
        saved = prefs.merge(session.preferences) if kind else prefs.empty()
        if kind:
            saved[kind] = [v for v in saved[kind] if v != value]
        session.preferences = saved
        db.commit()
        return saved


@app.get("/recipes/{recipe_id}")
def recipe_details(
    recipe_id: Annotated[int, Path(gt=0)], request: Request, token: SessionToken = None
):
    """Reload a saved card. Limited to recipes in the caller's own chats, to protect the quota."""
    with SessionLocal() as db:
        session = find_session(db, token)
        turns = load_turns(db, session.id, HISTORY_TURNS) if session else []
        if not any(r["id"] == recipe_id for t in turns for r in t.recipes):
            raise HTTPException(404, "Recipe not found in your chats.")
        session_id, preferences = session.id, prefs.merge(session.preferences)
    check_limits(request, session_id)
    try:
        recipe = get_recipe(recipe_id)
    except RecipeServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    conflict = prefs.find_conflict(recipe, preferences)
    if conflict:
        raise HTTPException(409, f"This recipe doesn't fit your limits: {conflict}.")
    return recipe
