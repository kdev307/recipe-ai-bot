"""LangGraph workflow: find recipes, then write a short reply about them."""
import logging
from functools import lru_cache
from typing import Any, TypedDict

from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from langgraph.graph import END, StateGraph

from backend.config import GROQ_API_KEY, GROQ_MODEL
from backend.spoonacular import search_recipes, strip_html

logger = logging.getLogger(__name__)

NO_RESULTS = (
    "I couldn't find recipes for that. Try naming a dish, or listing a few main ingredients."
)
LLM_FAILED = "I found some recipes for you. The details are in the cards below."

PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a friendly recipe assistant. The app shows a card for each recipe with its "
            "full ingredients, steps and nutrition, so do not repeat those lists.\n"
            "In Markdown, recommend one recipe and say why in 1-2 sentences, then give one bullet "
            "per recipe with its bold title and a one-sentence description. Use only the recipe "
            "data provided. If the recipes don't fit the request well, say so. No HTML.",
        ),
        ("human", "Request: {user_message}\n\nRecipes found:\n{recipes_text}"),
    ]
)


class AgentState(TypedDict, total=False):
    user_message: str
    recipes: list[dict[str, Any]]
    final_response: str


@lru_cache
def get_llm() -> ChatGroq:
    return ChatGroq(model=GROQ_MODEL, api_key=GROQ_API_KEY, temperature=0.6, timeout=30)


def find_recipes(state: AgentState) -> AgentState:
    return {"recipes": search_recipes(state["user_message"])}


def _describe(recipe: dict) -> str:
    nutrition = recipe["nutrition"]
    fields = {
        "Title": recipe["title"],
        "Minutes": recipe["readyInMinutes"],
        "Serves": recipe["servings"],
        "Calories": nutrition["calories"],
        "Protein": nutrition["protein"],
        "Ingredients": ", ".join(recipe["ingredients"]),
    }
    return "\n".join(f"{k}: {v}" for k, v in fields.items() if v)


def write_reply(state: AgentState) -> AgentState:
    recipes = state["recipes"]
    if not recipes:
        return {"final_response": NO_RESULTS}
    try:
        reply = (PROMPT | get_llm()).invoke(
            {
                "user_message": state["user_message"],
                "recipes_text": "\n---\n".join(_describe(r) for r in recipes),
            }
        )
        return {"final_response": strip_html(reply.content) or LLM_FAILED}
    except Exception as exc:  # The cards are still useful without the summary.
        logger.error("LLM reply failed (model %s): %s", GROQ_MODEL, type(exc).__name__)
        return {"final_response": LLM_FAILED}


graph = StateGraph(AgentState)
graph.add_node("find_recipes", find_recipes)
graph.add_node("write_reply", write_reply)
graph.set_entry_point("find_recipes")
graph.add_edge("find_recipes", "write_reply")
graph.add_edge("write_reply", END)
workflow = graph.compile()


def run_agent(message: str) -> dict:
    """Return {"text": markdown, "recipes": [...]}. Raises RecipeServiceError."""
    result = workflow.invoke({"user_message": message})
    return {"text": result["final_response"], "recipes": result["recipes"]}
