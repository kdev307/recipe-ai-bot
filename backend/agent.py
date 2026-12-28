"""LangGraph workflow: decide what the user wants, fetch recipes if needed, then reply."""
import html
import logging
import re
import secrets
from collections.abc import Callable
from functools import lru_cache
from typing import Any, Literal, TypedDict

import groq
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from backend import preferences as prefs
from backend.config import GROQ_API_KEY, GROQ_MODEL
from backend.spoonacular import (
    RESULT_COUNT,
    LibraryUnavailableError,
    get_recipe,
    search_recipes,
    strip_html,
)

logger = logging.getLogger(__name__)

NO_RESULTS = (
    "I couldn't find recipes for that. Try naming a dish, or listing a few main ingredients."
)
LLM_FAILED = "I found some recipes for you. The details are in the cards below."
ANSWER_FAILED = "Sorry, I couldn't write a reply just now. Please try again."


class AssistantBusyError(Exception):
    """The LLM is rate limited. The message is safe to show to users."""


class PlanningError(Exception):
    """The message wasn't understood. The text is safe to show to users."""


class Plan(BaseModel):
    """What to do with the user's latest message."""

    action: Literal["search", "recipe", "answer"] = Field(
        description="search: find new recipes. recipe: a follow-up about one "
        "recipe already shown, e.g. 'the ninth one' or 'how long does it take'. Asking for a dish by "
        "name is a search unless that recipe is in the chat. answer: no recipe data is needed, e.g. a greeting or general cooking question."
    )
    query: str = Field(
        description="For search: a short dish name or main ingredients, resolved using the chat, "
        "with no filler words. Otherwise empty."
    )
    ingredients: list[str] = Field(
        description="For search: each ingredient the user has or wants used, in English. Always "
        "empty for a named dish such as 'chicken satay', or for a general idea."
    )
    recipe_id: int = Field(
        description="For recipe: the id of the recipe shown. 0 if you can't tell which one, and for "
        "other actions."
    )
    allergies: list[str] = Field(
        description="Foods the LATEST message says someone eating is allergic to or intolerant of, "
        "in English, e.g. 'peanuts', 'lactose'. For an unusual group, list its foods too. Else empty."
    )
    exclusions: list[str] = Field(
        description="Other foods the LATEST message says to leave out or that they don't eat, in "
        "English. Not allergies. Else empty."
    )
    diets: list[str] = Field(
        description="Diets the LATEST message asks for or says they follow, e.g. 'vegetarian', "
        "'vegan', 'gluten free', 'ketogenic', 'halal', 'jain'. Else empty."
    )
    max_minutes: int = Field(
        description="The most time in minutes the LATEST message allows for cooking. 0 if unstated."
    )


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
            "need, allergy and ingredient limit mentioned in the chat or listed below. Replace a "
            "forbidden ingredient with a suitable one and don't mention the original anywhere. Include safe cooking "
            "temperatures or doneness checks for meat, fish and eggs. Do not name a source.",
        ),
        (
            "human",
            "Chat so far:\n{history}\n\nLatest message: {user_message}\n\nDish or ingredients: {query}"
            "\n\nHard limits: {limits}",
        ),
    ]
)

PLAN_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You route messages for a recipe assistant. Never reply to the user yourself. Use the chat so far to resolve follow-ups: "
            "'the first one' means the first recipe in the latest list shown. Missing an allergy "
            "could cause harm, so record every one the latest message states, even in passing.",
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
            "so do not repeat those lists. Never describe a recipe as safe, or as free of an allergen."
            "\n{task}",
        ),
        (
            "human",
            "Chat so far:\n{history}\n\nTheir limits: {limits}\n\n"
            "Latest message: {user_message}\n\nRecipes:\n{recipes_text}",
        ),
    ]
)

TASKS = {
    "search": "Recommend one recipe and say why in 1-2 sentences, then give a numbered list "
    "of every recipe in the order provided, each with its bold title and a one-sentence description. "
    "Use only the recipe data provided. "
    "If the recipes don't fit the request well, say so.",
    "recipe": "Answer the user's message about this recipe, using only the recipe data provided. "
    "If the data doesn't cover it, say so.",
    "answer": "Answer directly. Stick to food and cooking, and politely decline other topics. "
    "Don't invent links or claim to have looked up recipes.",
}


class AgentState(TypedDict, total=False):
    user_message: str
    history: list[dict[str, Any]]
    preferences: dict[str, list[str]]
    save_preferences: Callable[[dict], dict]
    emit: Callable[[dict], None]  # Sends progress to the user.
    plan: Plan
    recipes: list[dict[str, Any]]
    final_response: str


@lru_cache
def get_llm() -> ChatGroq:
    return ChatGroq(model=GROQ_MODEL, api_key=GROQ_API_KEY, temperature=0.4, timeout=30)


def _structured(schema: type[BaseModel]):
    # Strict mode constrains the output. Otherwise this model sometimes chats or echoes the schema.
    return get_llm().with_structured_output(schema, method="json_schema", strict=True)


def _history_text(history: list[dict]) -> str:
    lines = []
    for turn in history:
        lines.append(f"User: {turn['user_message']}")
        lines.append(f"Assistant: {turn['bot_response'][:600]}")
        for n, recipe in enumerate(turn["recipes"], 1):
            lines.append(f"  Recipe shown {n}: {recipe['title']} (id {recipe['id']})")
    return "\n".join(lines) or "(none)"


def ask_planner(message: str, history: list[dict]) -> Plan:
    planner = _structured(Plan)
    return (PLAN_PROMPT | planner).invoke(
        {"user_message": message, "history": _history_text(history)}
    )


def _busy() -> AssistantBusyError:
    logger.warning("Groq rate limit reached")
    return AssistantBusyError("The assistant is busy right now. Please try again in a minute.")


def _plan_or_raise(message: str, history: list[dict]) -> Plan:
    for attempt in (1, 2):
        try:
            plan = ask_planner(message, history)
            if plan is None:
                raise ValueError("no plan returned")
            return plan
        except groq.RateLimitError:
            raise _busy() from None
        except Exception as exc:
            logger.error("Planning failed (model %s): %s", GROQ_MODEL, type(exc).__name__)
    # Searching the raw message instead could miss a new allergy.
    raise PlanningError("I didn't quite catch that, so I haven't searched yet. Please try again.")


def _which_recipe(history: list[dict]) -> str:
    latest = next((t["recipes"] for t in reversed(history) if t["recipes"]), [])
    if not latest:
        return "Which recipe do you mean? Tell me the name of the dish."
    titles = "\n".join(f"{n}. {r['title']}" for n, r in enumerate(latest, 1))
    return f"Which recipe do you mean? The latest ones are:\n\n{titles}"


def make_plan(state: AgentState) -> AgentState:
    history = state["history"]
    plan = _plan_or_raise(state["user_message"], history)
    stated = {kind: getattr(plan, kind) for kind in prefs.KINDS}
    update: AgentState = {"plan": plan}
    if any(stated.values()):  # Saved before searching, so a later failure can't lose them.
        update["preferences"] = state["save_preferences"](stated)
    if plan.action == "recipe":
        shown = {r["id"] for turn in history for r in turn["recipes"]}
        if plan.recipe_id not in shown:
            return update | {"recipes": [], "final_response": _which_recipe(history)}
    return update


def ask_ai_recipe(message: str, history: list[dict], query: str, limits: str) -> AiRecipe:
    writer = _structured(AiRecipe)
    return (AI_RECIPE_PROMPT | writer).invoke(
        {
            "user_message": message,
            "history": _history_text(history),
            "query": query,
            "limits": limits,
        }
    )


def _limits_text(state: AgentState) -> str:
    text, minutes = prefs.describe(state["preferences"]), state["plan"].max_minutes
    if minutes > 0:
        text = "; ".join(filter(None, [text, f"at most {minutes} minutes"]))
    return text or "none"


def _fits(recipe: dict, state: AgentState) -> bool:
    minutes = state["plan"].max_minutes
    if minutes > 0 and not 0 < (recipe["readyInMinutes"] or 0) <= minutes:
        return False
    return prefs.find_conflict(recipe, state["preferences"]) is None


def write_ai_recipe(state: AgentState) -> dict | None:
    """Write a recipe the library can't provide, or return None if that isn't possible."""
    query = state["plan"].query or ", ".join(state["plan"].ingredients)
    for attempt in (1, 2):
        try:
            recipe = ask_ai_recipe(
                state["user_message"], state["history"], query, _limits_text(state)
            )
        except groq.RateLimitError:
            raise _busy() from None
        except Exception as exc:
            logger.error("AI recipe failed (model %s): %s", GROQ_MODEL, type(exc).__name__)
            return None
        if not (recipe and recipe.is_food and recipe.ingredients and recipe.steps):
            return None
        card = _ai_card(recipe)
        if _fits(card, state):
            return card
        logger.warning("AI recipe broke the user's limits (attempt %s)", attempt)
    return None


_FREE_CLAIM = re.compile(
    r"(?:\b[a-z]+-(?:,| and| &)* )*"  # "Dairy- and" in "Dairy- and Nut-Free"
    r"\b(?:tree )?[a-z]+[- ](?:free\b(?![- ](?:range|of|from)\b)|safe\b)|\ballerg[a-z]+[- ]friendly\b"
    r"|\bfree (?:of|from) [a-z]+(?: nuts?)?",
    re.IGNORECASE,
)


def _shown_title(title: str) -> str:
    """Drop claims like "peanut-free", which nobody has verified."""
    text = _FREE_CLAIM.sub("", re.sub(r"[\u2010-\u2015]", "-", title))
    if text == re.sub(r"[\u2010-\u2015]", "-", title):
        return title
    text = re.sub(r"\((?:\s|,|&|and\b)*\)", "", text)
    text = re.sub(r"\s+", " ", text).replace("( ", "(").replace(" )", ")").strip(" ,&-:")
    return re.sub(r"^(?:(?:and|&|,)\s*)+|\s+(?:and|with)$", "", text) or "AI recipe"


def _ai_card(recipe: AiRecipe) -> dict:
    return {
        # Negative, so it can never be mistaken for a Spoonacular id.
        "id": -1 - secrets.randbelow(2**31),
        "aiWritten": True,
        "title": _shown_title(recipe.title),
        "fullTitle": recipe.title,  # Only for checking limits.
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


def _follow_up(state: AgentState) -> AgentState:
    recipe_id = state["plan"].recipe_id
    if recipe_id < 0:  # AI-written recipes are saved in full with the chat.
        shown = (r for t in state["history"] for r in t["recipes"])
        recipe = next(r for r in shown if r["id"] == recipe_id)
    else:
        recipe = get_recipe(recipe_id)
    conflict = prefs.find_conflict(recipe, state["preferences"])
    if conflict:
        return {
            "recipes": [],
            "final_response": f"I'm not showing **{recipe['title']}** because {conflict}. "
            "Ask me for something similar that fits your limits.",
        }
    return {"recipes": [recipe]}


def find_recipes(state: AgentState) -> AgentState:
    plan = state["plan"]
    if state.get("final_response"):
        return {}
    if plan.action == "answer":
        return {"recipes": []}
    if plan.action == "recipe":
        return _follow_up(state)

    limited = _limits_text(state) != "none"
    error = None
    try:
        found = search_recipes(
            plan.query.strip(),
            plan.ingredients,
            prefs.search_filters(state["preferences"]),
            max(plan.max_minutes, 0),
        )
    except LibraryUnavailableError as exc:
        found, error = [], exc
    fitting = [r for r in found if _fits(r, state)][:RESULT_COUNT]
    if fitting:
        return {"recipes": fitting}

    recipe = write_ai_recipe(state)
    if recipe:
        if error:
            reason = error.reason
        elif limited:
            reason = "I couldn't find a library recipe that fits your limits"
        else:
            reason = "I couldn't find that in the recipe library"
        return {
            "recipes": [recipe],
            "final_response": f"{reason}, so I wrote this one myself: **{recipe['title']}**. "
            "It hasn't been tested, so check it as you cook.",
        }
    if error:
        raise error
    if limited:
        return {
            "recipes": [],
            "final_response": f"I couldn't find a recipe that fits your limits "
            f"({_limits_text(state)}). Try another dish, or change your limits.",
        }
    return {"recipes": [], "final_response": NO_RESULTS}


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


# Leaves food-safety advice alone, such as "isn't safe to eat" or "safe internal temperature".
_SAFE_CLAIM = re.compile(
    r"(?<!not )(?<!n't )(?<!never )\b(?:(?:completely|totally|perfectly|entirely|100%) )?"
    r"(?:[a-z]+-)?safe\b(?! (?:to|internal|cooking|minimum|temperature|handling))",
    re.IGNORECASE,
)


def _finish(state: AgentState, text: str) -> str:
    """Add what the user must be told, whatever the model wrote."""
    if state["recipes"] and prefs.is_set(state["preferences"]):
        text = _SAFE_CLAIM.sub("possible", text)
        text += (
            "\n\nI compared the listed ingredients with your limits "
            f"({prefs.describe(state['preferences'])}). That can miss things, so always check "
            "the labels yourself."
        )
    unknown = prefs.unsupported_diets(state["plan"].diets)
    if unknown:
        text += f"\n\nI can't check recipes for this diet, so I haven't applied it: {', '.join(unknown)}."
    return text


def _partial(raw: str, state: AgentState) -> str:
    """Clean text that is still being written, holding back anything that may change."""
    text = html.unescape(re.sub(r"&[^;\s]{0,10}$", "", raw))
    if text.rfind("<") > text.rfind(">"):  # Possibly half a tag.
        text = text[: text.rfind("<")]
    text = strip_html(text)
    if state["recipes"] and prefs.is_set(state["preferences"]):
        text = _SAFE_CLAIM.sub("possible", text)
    text = re.sub(r"\s*\S+\s+\S+$", "", text)
    return text + "**" if text.count("**") % 2 else text  # Close half-written bold.


def write_reply(state: AgentState) -> AgentState:
    recipes, action, emit = state["recipes"], state["plan"].action, state["emit"]
    if recipes:
        emit({"type": "recipes", "recipes": recipes})
    if state.get("final_response"):
        return {"final_response": _finish(state, state["final_response"])}
    failed = LLM_FAILED if recipes else ANSWER_FAILED
    raw, sent = "", 0
    try:
        for chunk in (REPLY_PROMPT | get_llm()).stream(
            {
                "task": TASKS[action],
                "history": _history_text(state["history"]),
                "limits": _limits_text(state),
                "user_message": state["user_message"],
                "recipes_text": "\n---\n".join(_describe(r, action == "recipe") for r in recipes)
                or "(none)",
            }
        ):
            raw += chunk.content
            if len(raw) - sent >= 24:
                sent = len(raw)
                emit({"type": "text", "text": _partial(raw, state)})
        text = strip_html(raw) or failed
    except Exception as exc:  # The cards are still useful without the summary.
        logger.error("LLM reply failed (model %s): %s", GROQ_MODEL, type(exc).__name__)
        text = failed
    return {"final_response": _finish(state, text)}


graph = StateGraph(AgentState)
graph.add_node("make_plan", make_plan)
graph.add_node("find_recipes", find_recipes)
graph.add_node("write_reply", write_reply)
graph.set_entry_point("make_plan")
graph.add_edge("make_plan", "find_recipes")
graph.add_edge("find_recipes", "write_reply")
graph.add_edge("write_reply", END)
workflow = graph.compile()


def run_agent(
    message: str,
    history: list[dict] | None = None,
    preferences: dict | None = None,
    save_preferences: Callable[[dict], dict] | None = None,
    emit: Callable[[dict], None] = lambda event: None,
) -> dict:
    """Return {"text": markdown, "recipes": [...]}.

    emit receives {"type": "recipes"} once, then {"type": "text"} with all the text so far.
    save_preferences stores newly stated limits and returns all of them combined. Raises
    RecipeServiceError, AssistantBusyError or PlanningError.
    """
    current = prefs.merge(preferences)
    result = workflow.invoke(
        {
            "user_message": message,
            "history": history or [],
            "preferences": current,
            "save_preferences": save_preferences or (lambda new: prefs.merge(current, new)),
            "emit": emit,
        }
    )
    return {"text": result["final_response"], "recipes": result["recipes"]}
