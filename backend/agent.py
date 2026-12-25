"""LangGraph workflow: decide what the user wants, fetch recipes if needed, then reply."""
import logging
import secrets
from functools import lru_cache
from typing import Any, Literal, TypedDict

import groq
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from backend.config import GROQ_API_KEY, GROQ_MODEL
from backend.spoonacular import QuotaExceededError, get_recipe, search_recipes, strip_html

logger = logging.getLogger(__name__)

NO_RESULTS = (
    "I couldn't find recipes for that. Try naming a dish, or listing a few main ingredients."
)
LLM_FAILED = "I found some recipes for you. The details are in the cards below."
ANSWER_FAILED = "Sorry, I couldn't write a reply just now. Please try again."


class AssistantBusyError(Exception):
    """The LLM is rate limited. The message is safe to show to users."""


class Plan(BaseModel):
    """What to do with the user's latest message."""

    action: Literal["search", "recipe", "answer"] = Field(
        description="search: find new recipes. recipe: the user means one specific recipe already "
        "shown. answer: no recipe data is needed, e.g. a greeting or general cooking question."
    )
    query: str = Field(
        description="For search: a short dish name or main ingredients, resolved using the chat, "
        "with no filler words. Otherwise empty."
    )
    names_dish: bool = Field(
        description="True if the user asks for a particular dish, e.g. 'besan chilla'. False for a "
        "list of ingredients or a general idea."
    )
    recipe_id: int = Field(description="For recipe: the id of the recipe shown. Otherwise 0.")


class AiRecipe(BaseModel):
    """A home-cooking recipe."""

    is_food: bool = Field(description="False if the request is not for ordinary, safe food.")
    title: str
    minutes: int = Field(description="Total time in minutes.")
    servings: int
    ingredients: list[str] = Field(description="Each with its quantity, e.g. '200 g rice'.")
    steps: list[str] = Field(description="Short, complete steps, without numbering.")
    calories: int = Field(description="Estimated kcal per serving.")
    protein_g: int = Field(description="Estimated grams per serving.")
    carbs_g: int = Field(description="Estimated grams per serving.")
    fat_g: int = Field(description="Estimated grams per serving.")


AI_RECIPE_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Write one authentic, practical home recipe for the request. Respect every dietary "
            "need, allergy and ingredient limit mentioned in the chat. Include safe cooking "
            "temperatures or doneness checks for meat, fish and eggs. Do not name a source.",
        ),
        (
            "human",
            "Chat so far:\n{history}\n\nLatest message: {user_message}\n\nDish or ingredients: {query}",
        ),
    ]
)

PLAN_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You route messages for a recipe assistant. Use the chat so far to resolve follow-ups: "
            "'the first one' means the first recipe in the latest list shown.",
        ),
        ("human", "Chat so far:\n{history}\n\nLatest message: {user_message}"),
    ]
)

REPLY_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a friendly recipe assistant. Reply briefly in Markdown, without HTML. "
            "The app shows a card for each recipe with its full ingredients, steps and nutrition, "
            "so do not repeat those lists.\n{task}",
        ),
        (
            "human",
            "Chat so far:\n{history}\n\nLatest message: {user_message}\n\nRecipes:\n{recipes_text}",
        ),
    ]
)

TASKS = {
    "search": "Recommend one recipe and say why in 1-2 sentences, then give a numbered list "
    "of every recipe in the order provided, each with its bold title and a one-sentence description. Use only the recipe data provided. "
    "If the recipes don't fit the request well, say so.",
    "recipe": "Answer the user's message about this recipe, using only the recipe data provided. "
    "If the data doesn't cover it, say so.",
    "answer": "Answer directly. Stick to food and cooking, and politely decline other topics. "
    "Don't invent links or claim to have looked up recipes.",
}


class AgentState(TypedDict, total=False):
    user_message: str
    history: list[dict[str, Any]]
    plan: Plan
    recipes: list[dict[str, Any]]
    fallback_reason: str  # Set when the recipe was written by the AI.
    final_response: str


@lru_cache
def get_llm() -> ChatGroq:
    return ChatGroq(model=GROQ_MODEL, api_key=GROQ_API_KEY, temperature=0.4, timeout=30)


def _history_text(history: list[dict]) -> str:
    lines = []
    for turn in history:
        lines.append(f"User: {turn['user_message']}")
        lines.append(f"Assistant: {turn['bot_response'][:600]}")
        for n, recipe in enumerate(turn["recipes"], 1):
            lines.append(f"  Recipe shown {n}: {recipe['title']} (id {recipe['id']})")
    return "\n".join(lines) or "(none)"


def ask_planner(message: str, history: list[dict]) -> Plan:
    # Tool calling: in JSON schema mode this model often echoes the schema instead.
    planner = get_llm().with_structured_output(Plan, method="function_calling")
    return (PLAN_PROMPT | planner).invoke(
        {"user_message": message, "history": _history_text(history)}
    )


def _busy() -> AssistantBusyError:
    logger.warning("Groq rate limit reached")
    return AssistantBusyError("The assistant is busy right now. Please try again in a minute.")


def make_plan(state: AgentState) -> AgentState:
    message, history = state["user_message"], state["history"]
    fallback = Plan(action="search", query=message, names_dish=False, recipe_id=0)
    try:
        plan = ask_planner(message, history)
    except groq.RateLimitError:  # Don't spend recipe quota on an unplanned search.
        raise _busy() from None
    except Exception as exc:  # A plain search is better than no answer.
        logger.error("Planning failed (model %s): %s", GROQ_MODEL, type(exc).__name__)
        return {"plan": fallback}
    shown = {r["id"] for turn in history for r in turn["recipes"]}
    if plan.action == "recipe" and plan.recipe_id not in shown:
        return {"plan": fallback}
    if plan.action == "search" and not plan.query.strip():
        return {"plan": fallback}
    return {"plan": plan}


def ask_ai_recipe(message: str, history: list[dict], query: str) -> AiRecipe:
    writer = get_llm().with_structured_output(AiRecipe, method="function_calling")
    return (AI_RECIPE_PROMPT | writer).invoke(
        {"user_message": message, "history": _history_text(history), "query": query}
    )


def write_ai_recipe(state: AgentState) -> dict | None:
    """Write a recipe the library can't provide, or return None if that isn't possible."""
    try:
        recipe = ask_ai_recipe(state["user_message"], state["history"], state["plan"].query)
    except groq.RateLimitError:
        raise _busy() from None
    except Exception as exc:
        logger.error("AI recipe failed (model %s): %s", GROQ_MODEL, type(exc).__name__)
        return None
    if not (recipe.is_food and recipe.ingredients and recipe.steps):
        return None
    return {
        # Negative, so it can never be mistaken for a Spoonacular id.
        "id": -1 - secrets.randbelow(2**31),
        "aiWritten": True,
        "title": recipe.title,
        "image": None,
        "sourceUrl": None,
        "sourceName": None,
        "readyInMinutes": recipe.minutes,
        "servings": recipe.servings,
        "summary": "",
        "ingredients": recipe.ingredients,
        "steps": recipe.steps,
        "nutrition": {
            "calories": str(recipe.calories),
            "protein": f"{recipe.protein_g}g",
            "carbs": f"{recipe.carbs_g}g",
            "fat": f"{recipe.fat_g}g",
        },
    }


def find_recipes(state: AgentState) -> AgentState:
    plan = state["plan"]
    if plan.action == "answer":
        return {"recipes": []}
    if plan.action == "recipe":
        if plan.recipe_id < 0:  # AI-written recipes are saved in full with the chat.
            shown = (r for t in state["history"] for r in t["recipes"])
            return {"recipes": [next(r for r in shown if r["id"] == plan.recipe_id)]}
        return {"recipes": [get_recipe(plan.recipe_id)]}

    quota_error = None
    try:
        recipes = search_recipes(plan.query, by_ingredients=not plan.names_dish)
    except QuotaExceededError as exc:
        recipes, quota_error = [], exc
    if recipes:
        return {"recipes": recipes}
    recipe = write_ai_recipe(state)
    if recipe:
        reason = (
            "The recipe library has reached its limit for now"
            if quota_error
            else "I couldn't find that in the recipe library"
        )
        return {"recipes": [recipe], "fallback_reason": reason}
    if quota_error:
        raise quota_error
    return {"recipes": []}


def _describe(recipe: dict, full: bool) -> str:
    nutrition = recipe["nutrition"]
    fields = {
        "Title": recipe["title"],
        "Minutes": recipe["readyInMinutes"],
        "Serves": recipe["servings"],
        "Calories": nutrition["calories"],
        "Protein": nutrition["protein"],
        "Ingredients": ", ".join(recipe["ingredients"]),
    }
    if full:
        fields |= {
            "Carbs": nutrition["carbs"],
            "Fat": nutrition["fat"],
            "Steps": " ".join(recipe["steps"]),
        }
    return "\n".join(f"{k}: {v}" for k, v in fields.items() if v)


def write_reply(state: AgentState) -> AgentState:
    recipes, action = state["recipes"], state["plan"].action
    if action == "search" and not recipes:
        return {"final_response": NO_RESULTS}
    if state.get("fallback_reason"):
        return {
            "final_response": f"{state['fallback_reason']}, so I wrote this one myself: "
            f"**{recipes[0]['title']}**. It hasn't been tested, so check it as you cook."
        }
    failed = LLM_FAILED if recipes else ANSWER_FAILED
    try:
        reply = (REPLY_PROMPT | get_llm()).invoke(
            {
                "task": TASKS[action],
                "history": _history_text(state["history"]),
                "user_message": state["user_message"],
                "recipes_text": "\n---\n".join(_describe(r, action == "recipe") for r in recipes)
                or "(none)",
            }
        )
        return {"final_response": strip_html(reply.content) or failed}
    except Exception as exc:  # The cards are still useful without the summary.
        logger.error("LLM reply failed (model %s): %s", GROQ_MODEL, type(exc).__name__)
        return {"final_response": failed}


graph = StateGraph(AgentState)
graph.add_node("make_plan", make_plan)
graph.add_node("find_recipes", find_recipes)
graph.add_node("write_reply", write_reply)
graph.set_entry_point("make_plan")
graph.add_edge("make_plan", "find_recipes")
graph.add_edge("find_recipes", "write_reply")
graph.add_edge("write_reply", END)
workflow = graph.compile()


def run_agent(message: str, history: list[dict] | None = None) -> dict:
    """Return {"text": markdown, "recipes": [...]}. Raises RecipeServiceError or AssistantBusyError."""
    result = workflow.invoke({"user_message": message, "history": history or []})
    return {"text": result["final_response"], "recipes": result["recipes"]}
