import json
import logging
import queue
import threading
from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from authlib.integrations.starlette_client import OAuthError
from fastapi import Cookie, FastAPI, HTTPException, Path, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, StringConstraints
from starlette.concurrency import run_in_threadpool
from starlette.middleware.sessions import SessionMiddleware

from backend import accounts, chats, config
from backend import preferences as prefs
from backend.agent import AssistantBusyError, PlanningError, run_agent
from backend.limits import RateLimiter
from backend.sessions import COOKIE_NAME, find_session, open_session, set_cookie
from backend.spoonacular import RecipeServiceError, get_recipe, get_similar
from db.migrate import migrate
from db.models import ChatSession, SessionLocal, User

logger = logging.getLogger(__name__)
logging.getLogger("uvicorn.access").addFilter(accounts.HideSignInCode())

session_limit = RateLimiter(config.SESSION_REQUESTS_PER_MINUTE, 60)
ip_limit = RateLimiter(config.IP_REQUESTS_PER_MINUTE, 60)
ip_daily_limit = RateLimiter(config.IP_REQUESTS_PER_DAY, 86_400)

SessionToken = Annotated[str | None, Cookie(alias=COOKIE_NAME)]
RecipeId = Annotated[int, Path(gt=0)]


@asynccontextmanager
async def lifespan(_: FastAPI):
    migrate()
    yield


app = FastAPI(title="RecipeAI", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[config.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Only holds a sign-in that is in progress. The user's session is a separate cookie.
app.add_middleware(
    SessionMiddleware,
    secret_key=accounts.state_secret(),
    session_cookie="recipe_sign_in",
    max_age=600,
    path="/auth",
    same_site="lax",
    https_only=config.COOKIE_SECURE,
)
google = accounts.google_client() if accounts.is_available() else None


class ChatRequest(BaseModel):
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]
    chat_id: str | None = None  # Leave out to start a new chat.


def check_limits(request: Request, owner: str | None) -> None:
    ip = request.client.host if request.client else "unknown"
    if owner is not None and not session_limit.allow(owner):
        raise HTTPException(429, "You're sending messages too quickly. Please wait a minute.")
    if not ip_limit.allow(ip):
        raise HTTPException(429, "Too many requests. Please wait a minute.")
    if not ip_daily_limit.allow(ip):
        raise HTTPException(429, "You've reached today's limit. Please come back tomorrow.")


def owner_key(session: ChatSession | None) -> str | None:
    if session is None:
        return None
    return f"user:{session.user_id}" if session.user_id else f"session:{session.id}"


@app.get("/")
def root():
    return {"message": "Chatbot API is running"}


def reply_events(chat_id: str, message: str, history: list[dict], preferences) -> Iterator[str]:
    """Stream the reply as one JSON event per line.

    The work runs in its own thread, so the reply is still saved, once, if the user disconnects.
    """
    events: queue.Queue[dict | None] = queue.Queue()

    def work() -> None:
        try:
            result = run_agent(
                message,
                history,
                preferences,
                lambda new: chats.add_preferences(chat_id, new),
                events.put,
            )
            chats.save_message(chat_id, message, result["text"], result["recipes"])
            events.put({"type": "done", "text": result["text"]})
        except (RecipeServiceError, AssistantBusyError, PlanningError) as exc:
            events.put({"type": "error", "detail": str(exc)})
        except Exception:
            logger.exception("Chat failed")
            events.put({"type": "error", "detail": "Something went wrong. Please try again."})
        finally:
            events.put(None)

    threading.Thread(target=work, daemon=True).start()
    yield json.dumps({"type": "chat", "id": chat_id}) + "\n"
    while (event := events.get()) is not None:
        yield json.dumps(event) + "\n"


@app.post("/chat")
def chat(body: ChatRequest, request: Request, token: SessionToken = None):
    with SessionLocal() as db:
        existing = find_session(db, token)
        check_limits(request, owner_key(existing))
        if body.chat_id and not chats.find(db, existing, body.chat_id):
            raise HTTPException(404, "Chat not found.")
        # Opened before searching, so stated allergies are kept even if the search fails.
        session, token = open_session(db, token)
        found = chats.find(db, session, body.chat_id) or chats.create(db, session, body.message)
        db.commit()
        history = chats.memory(db, found.id)
        events = reply_events(found.id, body.message, history, chats.preferences_of(db, session))
    response = StreamingResponse(
        events, media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )
    set_cookie(response, token)
    return response


@app.get("/me")
def me(token: SessionToken = None):
    with SessionLocal() as db:
        session = find_session(db, token)
        user = db.get(User, session.user_id) if session and session.user_id else None
        return {
            "user": {"name": user.name, "email": user.email} if user else None,
            "sign_in_available": google is not None,
        }


@app.get("/auth/google")
async def start_sign_in(request: Request):
    if google is None:
        raise HTTPException(404, "Google sign-in isn't set up.")
    try:
        return await google.authorize_redirect(request, config.GOOGLE_REDIRECT_URL)
    except Exception as exc:
        logger.error("Could not reach Google to start sign-in: %s", type(exc).__name__)
        return RedirectResponse(f"{config.FRONTEND_URL}/?signin=failed", 303)


@app.get(accounts.CALLBACK_PATH)
async def finish_sign_in(request: Request, token: SessionToken = None):
    if google is None:
        raise HTTPException(404, "Google sign-in isn't set up.")

    def back(result: str) -> RedirectResponse:
        request.session.clear()
        return RedirectResponse(f"{config.FRONTEND_URL}/?signin={result}", 303)

    try:
        google_token = await google.authorize_access_token(request)
        claims = google_token.get("userinfo") or {}
        if not claims.get("sub"):  # Authlib skips its checks if there is no ID token.
            raise ValueError("no verified identity")
    except OAuthError as exc:
        if exc.error == "access_denied":
            return back("cancelled")
        logger.warning("Google sign-in failed: %s", type(exc).__name__)
        return back("failed")
    except Exception as exc:
        logger.warning("Google sign-in failed: %s", type(exc).__name__)
        return back("failed")

    def save() -> str:
        with SessionLocal() as db:
            return accounts.sign_in(db, token, claims)

    response = back("ok")
    set_cookie(response, await run_in_threadpool(save))
    return response


@app.post("/auth/sign-out")
def sign_out(token: SessionToken = None):
    with SessionLocal() as db:
        new_token = accounts.sign_out(db, token)
    response = JSONResponse({"signed_out": True})
    set_cookie(response, new_token)
    return response


@app.delete("/account")
def delete_account(token: SessionToken = None):
    with SessionLocal() as db:
        session = find_session(db, token)
        if session is None or session.user_id is None:
            raise HTTPException(401, "Sign in to delete your account.")
        new_token = accounts.delete_account(db, session)
    response = JSONResponse({"deleted": True})
    set_cookie(response, new_token)
    return response


@app.get("/chats")
def list_chats(token: SessionToken = None):
    with SessionLocal() as db:
        return [
            {"id": c.id, "title": c.title} for c in chats.listed(db, find_session(db, token))
        ]


@app.get("/chats/{chat_id}")
def read_chat(chat_id: str, token: SessionToken = None):
    with SessionLocal() as db:
        session = find_session(db, token)
        found = chats.find(db, session, chat_id)
        if not found:
            raise HTTPException(404, "Chat not found.")
        return chats.messages_for_display(db, found.id, chats.preferences_of(db, session))


@app.delete("/chats/{chat_id}", status_code=204)
def delete_chat(chat_id: str, token: SessionToken = None):
    with SessionLocal() as db:
        found = chats.find(db, find_session(db, token), chat_id)
        if not found:
            raise HTTPException(404, "Chat not found.")
        chats.delete(db, [found.id])
        db.commit()


@app.get("/preferences")
def get_preferences(token: SessionToken = None):
    with SessionLocal() as db:
        return chats.preferences_of(db, find_session(db, token))


@app.delete("/preferences")
def clear_preferences(
    kind: Literal["allergies", "exclusions", "diets"] | None = None,
    value: str | None = None,
    token: SessionToken = None,
):
    """Clear one saved limit, or all of them when no kind is given."""
    with SessionLocal() as db:
        return chats.clear_preferences(db, find_session(db, token), kind, value)


def _own_recipe_limits(request: Request, token: str | None, recipe_id: int) -> dict:
    """Only recipes in the caller's own chats can be looked up, to protect the quota."""
    with SessionLocal() as db:
        session = find_session(db, token)
        if not chats.has_recipe(db, session, recipe_id):
            raise HTTPException(404, "Recipe not found in your chats.")
        check_limits(request, owner_key(session))
        return chats.preferences_of(db, session)


@app.get("/recipes/{recipe_id}")
def recipe_details(recipe_id: RecipeId, request: Request, token: SessionToken = None):
    """Reload the details of a saved card."""
    limits = _own_recipe_limits(request, token, recipe_id)
    try:
        recipe = get_recipe(recipe_id)
    except RecipeServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    conflict = prefs.find_conflict(recipe, limits)
    if conflict:
        raise HTTPException(409, f"This recipe doesn't fit your limits: {conflict}.")
    return recipe


@app.get("/recipes/{recipe_id}/similar")
def similar_recipes(recipe_id: RecipeId, request: Request, token: SessionToken = None):
    limits = _own_recipe_limits(request, token, recipe_id)
    try:
        found = get_similar(recipe_id)
    except RecipeServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    return [r for r in found if prefs.find_conflict(r, limits) is None]
