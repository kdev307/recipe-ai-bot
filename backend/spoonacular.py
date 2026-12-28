"""Spoonacular client: one call per search, up to three when ingredients are matched instead."""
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
FILTERED_RESULT_COUNT = 6  # Some may be dropped by our own ingredient check.
TIMEOUT_SECONDS = 12
MIN_INTERVAL_SECONDS = 1.05  # The free plan allows one request per second.
MAX_WAIT_SECONDS = 5


class RecipeServiceError(Exception):
    """Recipe lookup failed. The message is safe to show to users."""


class LibraryUnavailableError(RecipeServiceError):
    """The library can't answer now, so an AI-written recipe may be offered instead."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


class QuotaExceededError(LibraryUnavailableError):
    def __init__(self):
        super().__init__(
            "The recipe library has reached its daily limit",
            "The recipe service has reached its usage limit. Please try again later.",
        )


def _busy() -> LibraryUnavailableError:
    return LibraryUnavailableError(
        "The recipe library is busy right now",
        "The recipe service is busy right now. Please try again shortly.",
    )


def _not_responding() -> LibraryUnavailableError:
    return LibraryUnavailableError(
        "The recipe library isn't responding right now",
        "The recipe service can't be reached right now. Please try again shortly.",
    )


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
    """Space out calls. Raises instead of joining a queue longer than MAX_WAIT_SECONDS."""
    global _next_call
    with _pace_lock:
        now = time.monotonic()
        start = max(now, _next_call)
        if start - now > MAX_WAIT_SECONDS:
            logger.warning("Spoonacular request queue is full")
            raise _busy()
        _next_call = start + MIN_INTERVAL_SECONDS
    time.sleep(start - now)


def _header_number(resp: requests.Response, name: str, default: float) -> float:
    try:
        return float(resp.headers.get(name, default))
    except ValueError:
        return default


def _send(path: str, params: dict[str, Any]) -> requests.Response:
    if not budget_left():
        logger.warning("Daily Spoonacular budget reached")
        raise QuotaExceededError()
    _wait_for_turn()
    try:
        resp = requests.get(
            f"{BASE_URL}/{path}",
            params=params,
            headers={"x-api-key": SPOONACULAR_API_KEY or ""},
            timeout=TIMEOUT_SECONDS,
            allow_redirects=False,  # Never forward the key to another host.
        )
    except requests.RequestException as exc:
        logger.error("Spoonacular %s failed: %s", path, type(exc).__name__)
        raise _not_responding() from None
    record_usage(
        _header_number(resp, "X-API-Quota-Request", 1 if resp.status_code == 200 else 0),
        _header_number(resp, "X-API-Quota-Used", 0),
    )
    return resp


def _get(path: str, **params: Any) -> Any:
    resp = _send(path, params)
    if resp.status_code == 429:
        logger.warning("Spoonacular %s: rate limited, retrying once", path)
        time.sleep(MIN_INTERVAL_SECONDS)
        resp = _send(path, params)
    if resp.status_code == 200:
        try:
            return resp.json()
        except ValueError:
            logger.error("Spoonacular %s: response was not JSON", path)
            raise _not_responding() from None
    logger.error("Spoonacular %s: HTTP %s", path, resp.status_code)
    if resp.status_code == 402:
        raise QuotaExceededError()
    if resp.status_code == 429:
        raise _busy()
    if resp.status_code >= 500:
        raise _not_responding()
    raise RecipeServiceError("The recipe service returned an error. Please try again later.")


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


_cache: dict[tuple, tuple[float, list[dict]]] = {}


def search_recipes(
    query: str,
    ingredients: list[str] | None = None,
    filters: dict[str, str] | None = None,
    max_minutes: int = 0,
) -> list[dict]:
    """Return normalized recipes. [] means a genuine no-match; failures raise.

    ingredients also tries an ingredient match, so leave it empty for a named dish. That match
    ignores filters, so callers must always check the results themselves.
    """
    ingredients, filters = ingredients or [], filters or {}
    if RECIPE_CACHE_SECONDS <= 0:
        return _search(query, ingredients, filters, max_minutes)
    key = (
        " ".join(query.lower().split()), tuple(ingredients), tuple(filters.items()), max_minutes,
    )
    now = time.monotonic()
    for old in [k for k, (expires, _) in list(_cache.items()) if expires <= now]:
        _cache.pop(old, None)
    if key not in _cache:
        found = _search(query, ingredients, filters, max_minutes)
        _cache[key] = (now + RECIPE_CACHE_SECONDS, found)
    return _cache[key][1]


def get_recipe(recipe_id: int) -> dict:
    return _normalize(_get(f"{recipe_id}/information", includeNutrition="true"))


def get_similar(recipe_id: int) -> list[dict]:
    """Full recipes, because Spoonacular's similar list has no ingredients to check."""
    matches = _get(f"{recipe_id}/similar", number=RESULT_COUNT) or []
    return _get_many([m["id"] for m in matches if m.get("id")])


def _get_many(ids: list[int]) -> list[dict]:
    if not ids:
        return []
    found = _get("informationBulk", ids=",".join(map(str, ids)), includeNutrition="true")
    return [_normalize(r) for r in found or []]


def _search(
    query: str, ingredients: list[str], filters: dict[str, str], max_minutes: int
) -> list[dict]:
    params = {
        "number": FILTERED_RESULT_COUNT if filters or max_minutes else RESULT_COUNT,
        "addRecipeInformation": "true",
        "addRecipeInstructions": "true",
        "addRecipeNutrition": "true",
        "fillIngredients": "true",
        **filters,
    }
    if query:
        params["query"] = query
    if max_minutes:
        params["maxReadyTime"] = max_minutes
    results = _get("complexSearch", **params).get("results") or []
    if not results and ingredients:
        matches = _get(
            "findByIngredients",
            ingredients=",".join(ingredients),
            number=RESULT_COUNT,
            ranking=1,
            ignorePantry="true",
        )
        return _get_many([m["id"] for m in matches or [] if m.get("id")])
    return [_normalize(r) for r in results]
