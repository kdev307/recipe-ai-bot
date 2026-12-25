"""Spoonacular client: one call per search, two when the ingredient fallback is needed."""
import html
import logging
import re
import threading
import time
from typing import Any

import requests

from backend.config import RECIPE_CACHE_SECONDS, SPOONACULAR_API_KEY
from backend.limits import budget_left, record_usage

logger = logging.getLogger(__name__)

BASE_URL = "https://api.spoonacular.com/recipes"
RESULT_COUNT = 3
TIMEOUT_SECONDS = 12
MIN_INTERVAL_SECONDS = 1.05  # The free plan allows one request per second.
QUOTA_MESSAGE = "The recipe service has reached its usage limit. Please try again later."


class RecipeServiceError(Exception):
    """Recipe lookup failed. The message is safe to show to users."""


class QuotaExceededError(RecipeServiceError):
    pass


def strip_html(text: str | None) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n\s+\n", "\n\n", text).strip()


_pace_lock = threading.Lock()
_next_call = 0.0


def _wait_for_turn() -> None:
    global _next_call
    with _pace_lock:
        now = time.monotonic()
        start = max(now, _next_call)
        _next_call = start + MIN_INTERVAL_SECONDS
    time.sleep(start - now)


def _header_number(resp: requests.Response, name: str, default: float) -> float:
    try:
        return float(resp.headers.get(name, default))
    except ValueError:
        return default


def _get(path: str, **params: Any) -> Any:
    if not budget_left():
        logger.warning("Daily Spoonacular budget reached")
        raise QuotaExceededError(QUOTA_MESSAGE)
    _wait_for_turn()
    # Never log the exception text or URL: both contain the API key.
    try:
        resp = requests.get(
            f"{BASE_URL}/{path}",
            params={**params, "apiKey": SPOONACULAR_API_KEY},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        logger.error("Spoonacular %s failed: %s", path, type(exc).__name__)
        raise RecipeServiceError(
            "The recipe service can't be reached right now. Please try again shortly."
        ) from None

    record_usage(
        _header_number(resp, "X-API-Quota-Request", 1 if resp.status_code == 200 else 0),
        _header_number(resp, "X-API-Quota-Used", 0),
    )
    if resp.status_code in (402, 429):
        logger.error("Spoonacular %s: quota or rate limit (HTTP %s)", path, resp.status_code)
        raise QuotaExceededError(QUOTA_MESSAGE)
    if resp.status_code != 200:
        logger.error("Spoonacular %s: HTTP %s", path, resp.status_code)
        raise RecipeServiceError("The recipe service returned an error. Please try again later.")
    try:
        return resp.json()
    except ValueError:
        logger.error("Spoonacular %s: response was not JSON", path)
        raise RecipeServiceError(
            "The recipe service returned an error. Please try again later."
        ) from None


def _nutrition(info: dict) -> dict:
    nutrients = {n.get("name"): n for n in (info.get("nutrition") or {}).get("nutrients") or []}

    def amount(name: str, unit: str = "") -> str | None:
        value = (nutrients.get(name) or {}).get("amount")
        return None if value is None else f"{round(value)}{unit}"

    return {
        "calories": amount("Calories"),
        "carbs": amount("Carbohydrates", "g"),
        "fat": amount("Fat", "g"),
        "protein": amount("Protein", "g"),
    }


def _steps(info: dict) -> list[str]:
    steps = [
        strip_html(step.get("step"))
        for section in info.get("analyzedInstructions") or []
        for step in section.get("steps") or []
    ]
    if not steps:
        steps = re.split(r"(?<=[.!?])\s+", strip_html(info.get("instructions")))
    return [s.strip() for s in steps if s.strip()]


def _normalize(info: dict) -> dict:
    rid = info.get("id")
    return {
        "id": rid,
        "title": info.get("title"),
        "image": info.get("image")
        or (f"https://img.spoonacular.com/recipes/{rid}-636x393.jpg" if rid else None),
        "sourceUrl": info.get("sourceUrl") or info.get("spoonacularSourceUrl"),
        "sourceName": info.get("sourceName") or info.get("creditsText"),
        "readyInMinutes": info.get("readyInMinutes"),
        "servings": info.get("servings"),
        "summary": strip_html(info.get("summary")),
        "ingredients": [
            strip_html(i["original"])
            for i in info.get("extendedIngredients") or []
            if i.get("original")
        ],
        "steps": _steps(info),
        "nutrition": _nutrition(info),
    }


_cache: dict[tuple[str, bool], tuple[float, list[dict]]] = {}


def search_recipes(query: str, by_ingredients: bool = True) -> list[dict]:
    """Return normalized recipes. [] means a genuine no-match; failures raise.

    by_ingredients also tries an ingredient match, which gives unrelated results for dish names.
    """
    if RECIPE_CACHE_SECONDS <= 0:
        return _search(query, by_ingredients)
    key, now = (" ".join(query.lower().split()), by_ingredients), time.monotonic()
    for old in [k for k, (expires, _) in list(_cache.items()) if expires <= now]:
        _cache.pop(old, None)
    if key not in _cache:
        _cache[key] = (now + RECIPE_CACHE_SECONDS, _search(query, by_ingredients))
    return _cache[key][1]


def get_recipe(recipe_id: int) -> dict:
    return _normalize(_get(f"{recipe_id}/information", includeNutrition="true"))


def _search(query: str, by_ingredients: bool) -> list[dict]:
    data = _get(
        "complexSearch",
        query=query,
        number=RESULT_COUNT,
        addRecipeInformation="true",
        addRecipeInstructions="true",
        addRecipeNutrition="true",
        fillIngredients="true",
    )
    results = data.get("results") or []
    if not results and by_ingredients:
        matches = _get(
            "findByIngredients",
            ingredients=query,
            number=RESULT_COUNT,
            ranking=1,
            ignorePantry="true",
        )
        ids = [str(m["id"]) for m in matches or [] if m.get("id")]
        if ids:
            results = _get("informationBulk", ids=",".join(ids), includeNutrition="true")
    return [_normalize(r) for r in results]
