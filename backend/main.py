import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy.exc import SQLAlchemyError

from backend.agent import run_agent
from backend.spoonacular import RecipeServiceError
from db.database import Base, engine
from db.models import Conversation, SessionLocal

logger = logging.getLogger(__name__)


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
    user_id: Annotated[str, StringConstraints(min_length=1, max_length=100)] = "anonymous"
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: str
    user_message: str
    bot_response: str


@app.get("/")
def root():
    return {"message": "Chatbot API is running"}


# Plain `def`: FastAPI runs it in a worker thread, so a slow chat can't block others.
@app.post("/chat")
def chat(request: ChatRequest):
    try:
        result = run_agent(request.message)
    except RecipeServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except Exception:
        logger.exception("Chat failed")
        raise HTTPException(
            status_code=500, detail="Something went wrong. Please try again."
        ) from None

    try:
        with SessionLocal() as db:
            db.add(
                Conversation(
                    user_id=request.user_id,
                    user_message=request.message,
                    bot_response=result["text"],
                )
            )
            db.commit()
    except SQLAlchemyError:
        # The user still gets their answer; only the history entry is lost.
        logger.exception("Could not save conversation")
    return {"response": result}


@app.get("/conversations/{user_id}", response_model=list[ConversationResponse])
def get_conversations(user_id: str):
    with SessionLocal() as db:
        return (
            db.query(Conversation)
            .filter(Conversation.user_id == user_id)
            .order_by(Conversation.id)
            .all()
        )
