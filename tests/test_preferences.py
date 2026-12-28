import pytest

from backend import preferences as p


def limits(**kinds):
    return p.merge(kinds)


def recipe(*ingredients, title="Dinner", steps=()):
    return {"title": title, "ingredients": list(ingredients), "steps": list(steps)}


@pytest.mark.parametrize(
    "allergy, ingredient",
    [
        ("peanuts", "2 tbsp Peanut Butter"),
        ("peanuts", "1 cup groundnuts, crushed"),
        ("peanuts", "1/4 cup satay sauce"),
        ("peanuts", "handful of mixed nuts"),
        ("nuts", "50g cashews"),
        ("nuts", "roasted peanuts"),
        ("tree nuts", "1 tbsp chopped pecans"),
        ("lactose", "1 cup crème fraîche"),
        ("milk", "200 g paneer"),
        ("milk", "2 tbsp ghee"),
        ("dairy", "coconut milk and butter"),
        ("dairy", "dairy-free spread, or butter"),
        ("eggs", "3 tbsp mayonnaise"),
        ("coeliac", "2 cups all-purpose flour"),
        ("gluten", "2 tbsp soy sauce"),
        ("wheat", "4 rotis"),
        ("shellfish", "250 g prawns"),
        ("seafood", "2 anchovies"),
        ("seafood", "2 tbsp oyster sauce"),
        ("sesame", "1 tbsp tahini"),
        ("soya", "1 block tofu"),
        ("strawberries", "1 strawberry"),
        ("tomatoes", "2 ripe tomatoes"),
        ("coriander", "fresh cilantro"),
        ("nightshades", "2 red bell peppers"),
        ("nightshades", "1 tsp smoked paprika"),
    ],
)
def test_allergens_are_found(allergy, ingredient):
    assert p.find_conflict(recipe("salt", ingredient), limits(allergies=[allergy]))


@pytest.mark.parametrize(
    "allergy, ingredient",
    [
        ("nuts", "1/2 tsp nutmeg"),
        ("nightshades", "1 tsp black pepper"),
        ("nightshades", "2 sweet potatoes"),
        ("nuts", "1 butternut squash"),
        ("nuts", "1 can water chestnuts"),
        ("dairy", "1 can coconut milk"),
        ("dairy", "2 tbsp peanut butter"),
        ("dairy", "1 tsp cream of tartar"),
        ("eggs", "1 large eggplant"),
        ("gluten", "1 cup rice flour"),
        ("gluten", "200 g gluten-free pasta"),
        ("shellfish", "100 g oyster mushrooms"),
        ("peanuts", "sunflower seed butter (instead of peanut butter)"),
        ("peanuts", "2 tbsp pine nuts"),
    ],
)
def test_lookalikes_are_allowed(allergy, ingredient):
    assert p.find_conflict(recipe(ingredient), limits(allergies=[allergy])) is None


def test_allergen_only_in_title_or_steps_is_found():
    peanut = limits(allergies=["peanut"])
    assert p.find_conflict(recipe("noodles", title="Peanut Noodles"), peanut)
    assert p.find_conflict(recipe("noodles", steps=["Top with crushed peanuts."]), peanut)
    assert p.find_conflict(recipe("noodles", title="Peanut-Free Noodles"), peanut) is None


@pytest.mark.parametrize(
    "diet, bad, good",
    [
        ("vegetarian", "1 cup chicken stock", "1 cup vegetable stock"),
        ("veg", "2 tsp fish sauce", "1 can kidney beans"),
        ("vegan", "1 tbsp honey", "vegan butter"),
        ("pescatarian", "2 slices bacon", "1 salmon fillet"),
        ("keto", "1 cup rice", "1 avocado"),
        ("halal", "1 cup white wine", "1 lb beef"),
        ("jain", "2 cloves garlic", "1 cup spinach"),
    ],
)
def test_diets(diet, bad, good):
    assert p.find_conflict(recipe(bad), limits(diets=[diet]))
    assert p.find_conflict(recipe(good), limits(diets=[diet])) is None


def test_missing_ingredient_list_is_rejected_only_with_limits():
    assert p.find_conflict(recipe(), limits(exclusions=["onion"]))
    assert p.find_conflict(recipe(), p.empty()) is None


def test_merge_never_drops_an_allergy():
    merged = p.merge(limits(allergies=["peanut"]), limits(allergies=["Peanuts", "egg"]))
    assert merged["allergies"] == ["peanut", "egg"]


def test_search_filters():
    assert p.search_filters(
        limits(allergies=["nuts", "mango"], exclusions=["onions"], diets=["vegan", "gluten-free"])
    ) == {
        "intolerances": "Peanut,Tree Nut",
        "excludeIngredients": "mango,onion",
        "diet": "vegan,gluten free",
    }


def test_unknown_diets_are_reported_not_saved():
    assert p.unsupported_diets(["vegan", "carnivore diet"]) == ["carnivore"]
    assert limits(diets=["carnivore diet"])["diets"] == []
