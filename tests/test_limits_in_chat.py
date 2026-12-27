"""Allergies, exclusions, diets and time limits, end to end."""
import pytest

from backend import agent
from tests.conftest import FakeResponse
from tests.test_chat import RECIPE, ask

SATAY = RECIPE | {"id": 8, "title": "Chicken Satay", "extendedIngredients": [{"original": "3 tbsp peanut butter"}]}
NO_LIST = RECIPE | {"id": 9, "title": "Mystery", "extendedIngredients": []}
AI = agent.AiRecipe(
    is_food=True, title="Chicken Satay", minutes=30, servings=2,
    ingredients=["300 g chicken", "3 tbsp sunflower seed butter"], steps=["Grill."],
    calories=400, protein_g=30, carbs_g=10, fat_g=20,
)
AI_PEANUT = AI.model_copy(update={"ingredients": ["crushed peanuts"]})


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    monkeypatch.setattr("backend.main.check_limits", lambda *_: None)


@pytest.fixture
def ai(monkeypatch):
    def use(*recipes):
        queue = list(recipes)
        monkeypatch.setattr(
            agent, "ask_ai_recipe", lambda *_: queue.pop(0) if len(queue) > 1 else queue[0]
        )

    use(AI)
    return use


def found(*recipes):
    return FakeResponse({"results": list(recipes)})


def test_peanut_allergy_still_applies_ten_messages_later(client, spoon, plan, ai):
    plan("answer", allergies=["peanuts"])
    ask(client, "I'm allergic to peanuts")
    plan("answer")
    for n in range(10):
        ask(client, f"message {n}")
    seen = plan("search")
    spoon.replies["complexSearch"] = found(SATAY, NO_LIST)
    body = ask(client, "chicken satay").json()["response"]
    assert "allergic" not in str(seen[-1])  # It has left the chat memory.
    assert spoon.params[-1]["intolerances"] == "Peanut"
    assert "peanut" not in str(body["recipes"]).lower() and len(body["recipes"]) == 1
    assert "check the labels" in body["text"]


def test_ai_recipe_with_the_allergen_is_never_shown(client, spoon, plan, ai):
    plan("search", allergies=["peanuts"])
    spoon.replies["complexSearch"] = found()
    ai(AI_PEANUT, AI)
    assert ask(client).json()["response"]["recipes"][0]["ingredients"] == AI.ingredients
    ai(AI_PEANUT)
    body = ask(client).json()["response"]
    assert body["recipes"] == [] and "fits your limits" in body["text"]


def test_allergy_is_kept_when_the_search_fails(client, spoon, plan):
    plan("search", allergies=["peanuts"])
    spoon.replies["complexSearch"] = FakeResponse(status=401)
    assert ask(client).status_code == 503
    assert client.get("/preferences").json()["allergies"] == ["peanut"]


def test_ingredient_match_results_are_checked_too(client, spoon, plan):
    plan("search", ingredients=["chicken"], allergies=["peanuts"])
    spoon.replies = {
        "complexSearch": found(),
        "findByIngredients": FakeResponse([{"id": 7}, {"id": 8}]),
        "informationBulk": FakeResponse([RECIPE, SATAY]),
    }
    assert [r["id"] for r in ask(client).json()["response"]["recipes"]] == [7]


def test_time_limit_applies_to_one_request_only(client, spoon, plan):
    slow = RECIPE | {"id": 10, "readyInMinutes": 90}
    spoon.replies["complexSearch"] = found(slow, RECIPE)
    plan("search", max_minutes=30)
    assert [r["id"] for r in ask(client).json()["response"]["recipes"]] == [7]
    assert spoon.params[-1]["maxReadyTime"] == 30
    plan("search")
    assert [r["id"] for r in ask(client).json()["response"]["recipes"]] == [10, 7]
    assert "maxReadyTime" not in spoon.params[-1]


def test_limits_can_be_cleared(client, spoon, plan):
    plan("answer", allergies=["peanuts", "eggs"], exclusions=["onions"], diets=["vegan"])
    ask(client)
    assert client.get("/preferences").json() == {
        "allergies": ["peanut", "egg"], "exclusions": ["onion"], "diets": ["vegan"],
    }
    left = client.delete("/preferences", params={"kind": "allergies", "value": "egg"}).json()
    assert left["allergies"] == ["peanut"] and left["diets"] == ["vegan"]
    client.delete("/preferences")
    assert not any(client.get("/preferences").json().values())


def test_saved_cards_are_checked_against_newer_limits(client, spoon, plan, ai):
    spoon.replies = {"complexSearch": found(SATAY), "8/information": FakeResponse(SATAY)}
    ask(client)
    spoon.replies["complexSearch"] = found()
    ai(AI_PEANUT)
    ai_id = ask(client).json()["response"]["recipes"][0]["id"]
    plan("answer", allergies=["peanuts"])
    ask(client)
    assert client.get("/recipes/8").status_code == 409
    saved = client.get("/history").json()[1]["recipes"][0]
    assert saved["conflict"] and "ingredients" not in saved
    for recipe_id in (8, ai_id):
        plan("recipe", recipe_id=recipe_id)
        body = ask(client, "tell me more").json()["response"]
        assert body["recipes"] == [] and "not showing" in body["text"]


def test_recipes_are_never_called_safe(client, spoon, plan, monkeypatch):
    from langchain_core.language_models import FakeListChatModel

    reply = "This is perfectly safe for you, and nut-safe. Undercooked chicken is not safe to eat."
    monkeypatch.setattr(agent, "get_llm", lambda: FakeListChatModel(responses=[reply]))
    spoon.replies["complexSearch"] = found(RECIPE)
    plan("search", allergies=["peanuts"])
    text = ask(client).json()["response"]["text"]
    assert "perfectly safe" not in text and "nut-safe" not in text
    assert "not safe to eat" in text


def test_unsupported_diet_is_reported(client, spoon, plan):
    spoon.replies["complexSearch"] = found(RECIPE)
    plan("search", diets=["carnivore"])
    assert "can't check" in ask(client).json()["response"]["text"]
