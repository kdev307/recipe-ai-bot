import time

import pytest
import requests

from backend import agent, spoonacular
from tests.conftest import FakeResponse
from tests.test_chat import ask, messages

CHILLA = agent.AiRecipe(
    is_food=True, title="Besan Chilla", minutes=20, servings=2,
    ingredients=["1 cup gram flour"], steps=["Mix.", "Fry."],
    calories=220, protein_g=11, carbs_g=30, fat_g=6,
)


@pytest.fixture
def writer(monkeypatch, spoon):
    spoon.replies = {
        "complexSearch": FakeResponse({"results": []}),
        "findByIngredients": FakeResponse([]),
    }

    def use(recipe):
        monkeypatch.setattr(agent, "ask_ai_recipe", lambda *_: recipe)

    use(CHILLA)
    return use


def test_missing_dish_gets_a_labelled_ai_recipe(client, writer):
    body = ask(client, "chilla").json()["response"]
    recipe = body["recipes"][0]
    assert recipe["aiWritten"] is True and recipe["id"] < 0
    assert recipe["image"] is None and recipe["sourceUrl"] is None
    assert "wrote this one myself" in body["text"] and "tested" in body["text"]


def test_named_dish_skips_ingredient_matching(client, spoon, plan, writer):
    plan("search", ingredients=[])
    spoon.replies["findByIngredients"] = FakeResponse([{"id": 1}])
    assert ask(client, "chilla").json()["response"]["recipes"][0]["title"] == "Besan Chilla"
    assert spoon.calls == ["complexSearch"]


def test_quota_exhaustion_uses_ai_recipe_and_says_why(client, spoon, writer):
    spoon.replies["complexSearch"] = FakeResponse(status=402)
    body = ask(client, "chilla").json()["response"]
    assert "daily limit" in body["text"]
    assert body["recipes"][0]["title"] == "Besan Chilla"


@pytest.mark.parametrize(
    "reply, reason",
    [
        (FakeResponse(status=500), "isn't responding"),
        (requests.Timeout(), "isn't responding"),
        (FakeResponse(status=429), "is busy"),
    ],
)
def test_outage_uses_ai_recipe_and_says_why(client, spoon, writer, reply, reason):
    spoon.replies["complexSearch"] = reply
    body = ask(client, "chilla").json()["response"]
    assert reason in body["text"] and body["recipes"][0]["aiWritten"]


def test_bad_key_is_still_reported(client, spoon, writer):
    spoon.replies["complexSearch"] = FakeResponse(status=401)
    assert ask(client, "chilla").status_code == 503


def test_full_queue_uses_ai_recipe(client, spoon, writer, monkeypatch):
    monkeypatch.setattr(spoonacular, "_next_call", time.monotonic() + 60)
    body = ask(client, "chilla").json()["response"]
    assert "is busy" in body["text"] and spoon.calls == []


def test_ai_recipe_is_saved_in_full_and_answers_follow_ups(client, spoon, plan, writer):
    recipe = ask(client, "chilla").json()["response"]["recipes"][0]
    assert messages(client)[0]["recipes"] == [recipe]
    calls = len(spoon.calls)
    plan("recipe", recipe_id=recipe["id"])
    assert ask(client, "how long?").json()["response"]["recipes"] == [recipe]
    assert len(spoon.calls) == calls


def test_non_food_request_is_not_written(client, writer):
    writer(CHILLA.model_copy(update={"is_food": False}))
    assert ask(client, "chilla").json()["response"] == {"text": agent.NO_RESULTS, "recipes": []}


@pytest.mark.parametrize(
    "title, shown",
    [
        ("Aloo Paratha (Peanut\u2011Free)", "Aloo Paratha"),
        ("Peanut-Free Aloo Paratha", "Aloo Paratha"),
        ("Tree Nut Free Brownies", "Brownies"),
        ("Dairy- and Nut-Free Cake", "Cake"),
        ("Gluten-Free, Dairy-Free & Nut-Free Pancakes", "Pancakes"),
        ("Pancakes (Gluten-Free and Egg-Free)", "Pancakes"),
        ("Allergy-Friendly Noodles", "Noodles"),
        ("Curry Free From Peanuts", "Curry"),
        ("Free-Range Chicken Curry", "Free-Range Chicken Curry"),
        ("Roast Free Range Chicken", "Roast Free Range Chicken"),
        ("Stir\u2011Fried Rice", "Stir\u2011Fried Rice"),
        ("Gluten-Free", "AI recipe"),
    ],
)
def test_ai_titles_make_no_free_claims(title, shown):
    assert agent._shown_title(title) == shown


def test_cleaned_title_does_not_hide_a_recipe_that_fits(client, plan, writer):
    writer(
        CHILLA.model_copy(update={"title": "Gluten-Free Bread", "ingredients": ["2 cups rice flour"]})
    )
    plan("search", allergies=["gluten"])
    body = ask(client, "bread").json()["response"]
    assert [r["title"] for r in body["recipes"]] == ["Bread"]
    assert "free" not in body["text"].lower()
    saved = messages(client)[0]["recipes"][0]
    assert saved["title"] == "Bread" and saved["steps"]
