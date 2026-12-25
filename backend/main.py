import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Cookie, FastAPI, HTTPException, Path, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy.exc import SQLAlchemyError

from backend import config
from backend.agent import AssistantBusyError, run_agent
from backend.limits import RateLimiter
from backend.sessions import COOKIE_NAME, find_session, open_session, set_cookie
from backend.spoonacular import RecipeServiceError, get_recipe
from db.database import Base, engine
from db.models import ChatTurn, SessionLocal

logger = logging.getLogger(__name__)

MEMORY_TURNS = 5
HISTORY_TURNS = 100

session_limit = RateLimiter(config.SESSION_REQUESTS_PER_MINUTE, 60)
ip_limit = RateLimiter(config.IP_REQUESTS_PER_MINUTE, 60)
ip_daily_limit = RateLimiter(config.IP_REQUESTS_PER_DAY, 86_400)

SessionToken = Annotated[str | None, Cookie(alias=COOKIE_NAME)]


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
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
    model_config = ConfigDict(from_attributes=True)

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


# Plain `def`: FastAPI runs it in a worker thread, so a slow chat can't block others.
@app.post("/chat")
def chat(body: ChatRequest, request: Request, response: Response, token: SessionToken = None):
    with SessionLocal() as db:
        session = find_session(db, token)
        session_id = session.id if session else None
        turns = load_turns(db, session_id, MEMORY_TURNS) if session else []
        history = [
            {
                "user_message": t.user_message,
                "bot_response": t.bot_response,
                "recipes": t.recipes,
            }
            for t in turns
        ]
    check_limits(request, session_id)

    try:
        result = run_agent(body.message, history)
    except (RecipeServiceError, AssistantBusyError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except Exception:
        logger.exception("Chat failed")
        raise HTTPException(
            status_code=500, detail="Something went wrong. Please try again."
        ) from None

    try:
        with SessionLocal() as db:
            session, token = open_session(db, token)
            db.add(
                ChatTurn(
                    session_id=session.id,
                    user_message=body.message,
                    bot_response=result["text"],
                    recipes=[saved_recipe(r) for r in result["recipes"]],
                )
            )
            db.commit()
        set_cookie(response, token)
    except SQLAlchemyError:
        # The user still gets their answer; only the history entry is lost.
        logger.exception("Could not save chat")
    return {"response": result}


@app.get("/history", response_model=list[TurnResponse])
def history(token: SessionToken = None):
    with SessionLocal() as db:
        session = find_session(db, token)
        return load_turns(db, session.id, HISTORY_TURNS) if session else []


@app.get("/recipes/{recipe_id}")
def recipe_details(recipe_id: Annotated[int, Path(gt=0)], request: Request, token: SessionToken = None):
    """Reload a saved card. Limited to recipes in the caller's own chats, to protect the quota."""
    with SessionLocal() as db:
        session = find_session(db, token)
        session_id = session.id if session else None
        turns = load_turns(db, session_id, HISTORY_TURNS) if session else []
        if not any(r["id"] == recipe_id for t in turns for r in t.recipes):
            raise HTTPException(404, "Recipe not found in your chats.")
    check_limits(request, session_id)
    try:
        return get_recipe(recipe_id)
    except RecipeServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
