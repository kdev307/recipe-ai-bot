"""Allergies, exclusions and diets: normalizing them, and checking recipes against them.

Matching is by ingredient words, so it can miss hidden ingredients. Nothing here proves that a
recipe is safe, and the app must never say so.
"""
import re
import unicodedata
from functools import lru_cache

KINDS = ("allergies", "exclusions", "diets")
MAX_LENGTH = 40

_FISH = (
    "fish|salmon|tuna|cod|haddock|halibut|tilapia|trout|mackerel|sardine|anchovy|herring|bass|"
    "snapper|catfish|mahi mahi|swordfish|pollock|sole|flounder|monkfish|eel|caviar|roe|surimi|"
    "bonito|dashi|worcestershire|caesar dressing|rohu|hilsa|pomfret|basa|kipper|whitebait|tobiko|"
    "branzino|grouper|perch|barramundi|sprat|turbot|sea bream|lox|nam pla|furikake"
)
_SHELLFISH = (
    "shellfish|shrimp|prawn|crab|crabmeat|lobster|crayfish|crawfish|langoustine|scampi|scallop|"
    "clam|mussel|oyster|squid|calamari|octopus|cuttlefish|krill|cockle|whelk|abalone|conch|"
    "belacan|xo sauce"
)
_TREE_NUT = (
    "nut|almond|cashew|walnut|pecan|pistachio|hazelnut|filbert|macadamia|brazil nut|pine nut|"
    "pinenut|pinon|pignoli|chestnut|praline|marzipan|nutella|frangipane|amaretti|amaretto|gianduja|"
    "nougat|pesto|kaju|badam|baklava"
)
_PEANUT = (
    "peanut|groundnut|ground nut|monkey nut|mixed nuts|cocktail nuts|beer nuts|nuts|arachis|"
    "satay sauce|satay paste|goober|moongphali"
)
_DAIRY = (
    "dairy|milk|butter|cheese|cream|creme|creamer|yogurt|yoghurt|ghee|paneer|whey|casein|curd|"
    "khoya|khoa|mawa|malai|dahi|lassi|raita|buttermilk|kefir|custard|half and half|half-and-half|"
    "mozzarella|parmesan|parmigiano|pecorino|romano cheese|cheddar|feta|ricotta|brie|camembert|"
    "mascarpone|gruyere|halloumi|gouda|gorgonzola|provolone|queso|cotija|velveeta|asiago|"
    "manchego|stilton|roquefort|monterey jack|pepper jack|colby|havarti|burrata|labneh|quark|"
    "ice cream|gelato|dulce de leche|lactose|milkshake|bechamel|alfredo|ranch dressing|milkfat|"
    "ranch|condensed milk|evaporated milk|skyr|clotted|milk chocolate|white chocolate|emmental|"
    "edam|neufchatel|boursin|bearnaise|hollandaise|caesar dressing|pesto|crema"
)
_EGG = (
    "egg|yolk|albumen|albumin|mayonnaise|mayo|meringue|aioli|hollandaise|bearnaise|egg white|"
    "eggwash|eggnog|custard|tartar sauce|caesar dressing|lecithin e322|brioche|challah|marshmallow fluff"
)
_GLUTEN = (
    "gluten|wheat|flour|barley|rye|malt|beer|ale|lager|stout|seitan|couscous|bulgur|bulghur|semolina|"
    "spelt|farro|kamut|einkorn|durum|bread|breadcrumb|bread crumb|panko|crouton|bun|roll|bagel|"
    "baguette|brioche|ciabatta|focaccia|sourdough|pita|naan|roti|chapati|paratha|atta|maida|sooji|"
    "suji|rava|pasta|spaghetti|penne|macaroni|fettuccine|linguine|lasagna|lasagne|rigatoni|farfalle|"
    "fusilli|orzo|ravioli|tortellini|vermicelli|noodle|ramen|udon|gnocchi|tortilla|wrap|cracker|"
    "biscuit|cookie|cake|pastry|phyllo|filo|puff pastry|pie crust|pizza dough|pizza crust|dough|"
    "pretzel|graham|soy sauce|shoyu|teriyaki|hoisin|matzo|wonton|dumpling wrapper|egg roll wrapper|"
    "muffin|waffle|pancake mix|stuffing|oreo|roux|digestive|croissant|texas toast|freekeh|ditalini|"
    "ziti|bucatini|angel hair|tagliatelle|pappardelle|bisquick|cornbread mix|triticale"
)
_SOY = (
    "soy|soya|soybean|tofu|tempeh|edamame|miso|tamari|natto|shoyu|teriyaki|hoisin|tvp|"
    "textured vegetable protein|yuba|okara|bean curd|soy sauce|gochujang|ponzu|doenjang|"
    "liquid aminos"
)
_LEGUME = (
    f"{_SOY}|{_PEANUT}|bean|lentil|pea|chickpea|garbanzo|dal|daal|dhal|besan|gram flour|hummus|"
    "falafel|moong|urad|chana|rajma|legume|lupin"
)
_MEAT = (
    "meat|beef|steak|veal|pork|bacon|ham|prosciutto|pancetta|salami|pepperoni|chorizo|sausage|"
    "bratwurst|hot dog|frankfurter|lamb|mutton|goat|venison|bison|rabbit|chicken|turkey|duck|goose|"
    "quail|poultry|giblet|liver|kidney|oxtail|brisket|sirloin|ribeye|rib|mince|keema|kielbasa|"
    "andouille|bologna|pastrami|corned beef|guanciale|mortadella|lard|suet|tallow|gelatin|gelatine|"
    "bone broth|meatball|oxo|drippings|hen|foie gras|jerky|tenderloin|carnitas|chuck roast|spam"
)
_PORK = (
    "pork|bacon|ham|prosciutto|pancetta|salami|pepperoni|chorizo|lard|guanciale|mortadella|"
    "gelatin|gelatine|carnitas|bratwurst|andouille|kielbasa|spam|gammon|pig"
)
_ALCOHOL = (
    "alcohol|wine|beer|ale|lager|stout|rum|vodka|whiskey|whisky|bourbon|brandy|cognac|gin|tequila|"
    "sherry|marsala|port wine|sake|mirin|liqueur|champagne|prosecco|vermouth|kahlua|amaretto|"
    "cointreau|triple sec|grand marnier|scotch|cider beer|hard cider"
)
_GRAIN = (
    f"{_GLUTEN}|grain|rice|corn|cornmeal|cornstarch|polenta|grits|masa|hominy|oat|oatmeal|quinoa|"
    "millet|sorghum|amaranth|teff|buckwheat|cereal|granola|popcorn|poha|bajra|jowar|ragi"
)
_SUGAR = (
    "sugar|honey|maple syrup|corn syrup|agave|molasses|jaggery|golden syrup|candy|syrup|jam|jelly|"
    "ketchup|soda"
)
_ROOTS = (
    "onion|garlic|potato|shallot|leek|scallion|spring onion|carrot|beet|beetroot|radish|turnip|"
    "ginger|yam|sweet potato|chive|green onion|parsnip|taro|cassava|aloo"
)

# name: (words that match, phrases that only look like a match)
_FREE = r"(?:vegan|plant[- ]based|dairy[- ]free|non[- ]?dairy)(?: [a-z]+){1,2}"
_GROUPS: dict[str, tuple[str, str]] = {
    "peanut": (_PEANUT, r"(?:pine|brazil|tiger|tree) nuts"),
    "tree nut": (_TREE_NUT, r"water chestnuts?|ground ?nuts?|monkey nuts?|tiger nuts?|nut[- ]free"),
    "dairy": (
        _DAIRY,
        r"(?:coconut|almond|soy|soya|oat|rice|cashew|hemp|nut|pea) (?:milk|cream|yogh?urt|butter|creamer)|"
        r"(?:peanut|sunflower(?: seed)?|seed|sesame|cocoa|cacao|shea|apple|pumpkin|hazelnut|walnut|pecan|pistachio) butter|"
        rf"cream of (?:tartar|coconut)|butter (?:beans?|lettuce)|bean curd|{_FREE}",
    ),
    "egg": (
        _EGG,
        r"(?:flax|chia|vegan) eggs?|egg[- ]free(?: [a-z]+){1,2}|eggless(?: [a-z]+){1,2}|"
        r"egg (?:replacer|substitute)|vegan [a-z]+",
    ),
    "gluten": (
        _GLUTEN,
        r"gluten[- ]free(?: [a-z]+){1,3}|"
        r"(?:rice|corn|almond|coconut|chickpea|gram|besan|tapioca|potato|buckwheat|sorghum|millet|"
        r"quinoa|cassava|soy|teff|garbanzo bean|chickpea|masa|bajra|jowar|ragi) (?:flour|noodles?|"
        r"pasta|vermicelli|tortillas?|crackers?|cakes?|bread)|glass noodles?|(?:sirloin|rump|chuck) roll|"
        r"ginger (?:ale|beer)|tamari",
    ),
    "grain": (_GRAIN, r"(?:almond|coconut|cassava) flour|cauliflower rice|grain[- ]free(?: [a-z]+){1,2}"),
    "fish": (_FISH, r"fish[- ]free|vegan [a-z]+(?: [a-z]+)?"),
    "shellfish": (_SHELLFISH, r"oyster mushrooms?|oyster crackers?"),
    "sesame": (
        "sesame|tahini|tahina|hummus|gomasio|gomashio|benne|til seeds|gingelly|halva|halvah|zaatar|"
        "za'atar|everything bagel|dukkah|furikake|baba ganoush",
        r"sesame[- ]free",
    ),
    "soy": (_SOY, r"soy[- ]free(?: [a-z]+){1,2}"),
    "sulfite": (
        "sulfite|sulphite|sulfur dioxide|wine|wine vinegar|dried apricot|dried fruit|raisin|sultana|"
        "molasses|sauerkraut|bottled lemon juice|cider|beer|dried cranberry|maraschino",
        r"(?:sulfite|sulphite)[- ]free",
    ),
    "meat": (
        _MEAT,
        r"(?:vegan|vegetarian|veggie|plant[- ]based|meatless|meat[- ]free|soy|tofu|imitation) "
        r"[a-z]+(?: [a-z]+)?|beef(?:steak)? tomato(?:es)?|celery ribs?|ribs? (?:of )?celery|"
        r"(?:coconut|mushroom|nut) meat|kidney beans?|chicken of the woods|(?:cauliflower|mushroom) steaks?",
    ),
    "legume": (_LEGUME, r"(?:coffee|vanilla|cocoa|cacao) beans?|vanilla bean"),
    "pork": (_PORK, r"(?:turkey|beef|chicken|vegan|vegetarian|veggie) (?:bacon|ham|sausage|pepperoni|salami|chorizo)|"
                    r"(?:beef|halal|vegan) gelatine?"),
    "alcohol": (_ALCOHOL, r"(?:wine|cider) vinegar|ginger (?:ale|beer)|root beer|alcohol[- ]free(?: [a-z]+)?|"
                          r"non[- ]alcoholic [a-z]+"),
    "sugar": (_SUGAR, r"sugar[- ]free(?: [a-z]+){1,2}|sugar snap(?: peas?)?|sugar pumpkin"),
    "root vegetable": (_ROOTS, r""),
    "nightshade": (
        "nightshade|tomato|passata|marinara|ketchup|salsa|potato|aloo|eggplant|aubergine|brinjal|"
        "bell pepper|capsicum|chilli|chili|chile|jalapeno|serrano|habanero|poblano|cayenne|paprika|"
        "pimento|pimiento|red pepper|green pepper|yellow pepper|sweet pepper|hot pepper|pepper flake|"
        "tomatillo|goji|hot sauce|sriracha|tabasco|harissa|gochujang|curry powder|garam masala",
        r"sweet potato(?:es)?|nightshade[- ]free",
    ),
    "honey": ("honey|honeycomb|beeswax|shellac|isinglass", r"honeydew|honeynut|honeycrisp"),
}
_COMPOSITES = {"seafood": ("fish", "shellfish"), "nut": ("peanut", "tree nut")}

_ALIASES = {
    "peanut": "groundnut|monkey nut",
    "tree nut": "almond nut|treenut",
    "nut": "nuts|all nuts|any nuts|mixed nuts",
    "dairy": "milk|lactose|cow milk|cows milk|cow's milk|milk protein|casein|whey|milk product|dairy product",
    "egg": "egg white|egg yolk",
    "gluten": "coeliac|celiac|coeliac disease|celiac disease|wheat|wheat flour|gluten free",
    "seafood": "",
    "fish": "finned fish",
    "shellfish": "crustacean|mollusc|mollusk",
    "soy": "soya|soybean|soy bean|soya bean",
    "sesame": "sesame seed",
    "sulfite": "sulphite|sulfites",
    "meat": "red and white meat|all meat",
    "legume": "pulse",
    "root vegetable": "root veg",
}

# diet: (groups to avoid, Spoonacular's diet name or None)
_DIETS: dict[str, tuple[tuple[str, ...], str | None]] = {
    "vegetarian": (("meat", "seafood"), "vegetarian"),
    "lacto vegetarian": (("meat", "seafood", "egg"), "lacto-vegetarian"),
    "ovo vegetarian": (("meat", "seafood", "dairy"), "ovo-vegetarian"),
    "vegan": (("meat", "seafood", "dairy", "egg", "honey"), "vegan"),
    "pescetarian": (("meat",), "pescetarian"),
    "gluten free": (("gluten",), "gluten free"),
    "dairy free": (("dairy",), None),
    "ketogenic": (("grain", "sugar", "legume"), "ketogenic"),
    "paleo": (("grain", "dairy", "legume", "sugar"), "paleo"),
    "primal": (("grain", "legume", "sugar"), "primal"),
    "low fodmap": (("gluten", "legume", "root vegetable", "honey"), "low fodmap"),
    "whole30": (("grain", "dairy", "legume", "sugar", "alcohol"), "whole30"),
    "halal": (("pork", "alcohol"), None),
    "jain": (("meat", "seafood", "egg", "root vegetable", "honey"), "vegetarian"),
}
_DIET_ALIASES = {
    "veg": "vegetarian", "veggie": "vegetarian", "lactovegetarian": "lacto vegetarian",
    "ovovegetarian": "ovo vegetarian", "plant based": "vegan", "pescatarian": "pescetarian",
    "keto": "ketogenic", "paleolithic": "paleo", "fodmap": "low fodmap", "whole 30": "whole30",
    "lactose free": "dairy free", "coeliac": "gluten free", "celiac": "gluten free",
    "eggless vegetarian": "lacto vegetarian",
}
_INTOLERANCES = {
    "peanut": ["Peanut"], "tree nut": ["Tree Nut"], "nut": ["Peanut", "Tree Nut"],
    "dairy": ["Dairy"], "egg": ["Egg"], "gluten": ["Gluten"], "grain": ["Grain"],
    "seafood": ["Seafood"], "fish": ["Seafood"], "shellfish": ["Shellfish"],
    "sesame": ["Sesame"], "soy": ["Soy"], "sulfite": ["Sulfite"],
}
_SYNONYMS = [
    {"coriander", "cilantro"}, {"shrimp", "prawn"}, {"aubergine", "eggplant", "brinjal"},
    {"chilli", "chili", "chile", "chilies", "chillies"}, {"courgette", "zucchini"},
    {"capsicum", "bell pepper"}, {"spring onion", "scallion", "green onion"},
    {"beetroot", "beet"}, {"garbanzo", "chickpea"}, {"okra", "bhindi", "ladies finger"},
]


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", text).strip()


def _singular(phrase: str) -> str:
    head, _, last = phrase.rpartition(" ")
    if last.endswith("ies") and len(last) > 4:
        last = last[:-3] + "y"
    elif last.endswith(("oes", "shes", "ches", "xes")):
        last = last[:-2]
    elif last.endswith("s") and not last.endswith(("ss", "us", "is")) and len(last) > 3:
        last = last[:-1]
    return f"{head} {last}".strip()


_CANONICAL = {name: name for name in (*_GROUPS, *_COMPOSITES)}
for _name, _others in _ALIASES.items():
    _CANONICAL |= {other: _name for other in _others.split("|") if other}


def _clean_food(value: str) -> str:
    text = re.sub(r"[^a-z0-9' -]", " ", _plain(value))
    text = re.sub(r"\b(allergy|allergies|intolerance|products?)\b", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" -'")[:MAX_LENGTH].strip()
    return _CANONICAL.get(text) or _CANONICAL.get(_singular(text)) or _singular(text)


def _clean_diet(value: str) -> str:
    text = re.sub(r"\b(diet|a|an)\b", " ", _plain(value).replace("-", " "))
    text = re.sub(r"\s+", " ", text).strip()
    return _DIET_ALIASES.get(text, text)


def empty() -> dict[str, list[str]]:
    return {kind: [] for kind in KINDS}


def unsupported_diets(diets: list[str]) -> list[str]:
    """Diets we can't check, so the user must be told instead of being given false confidence."""
    return [d for d in dict.fromkeys(map(_clean_diet, diets)) if d and d not in _DIETS]


def merge(*sources: dict | None) -> dict[str, list[str]]:
    """Combine and normalize. Nothing already present is ever dropped."""
    merged = empty()
    for source in sources:
        for kind in KINDS:
            clean = _clean_diet if kind == "diets" else _clean_food
            for value in (source or {}).get(kind) or []:
                item = clean(value)
                if item and item not in merged[kind] and (kind != "diets" or item in _DIETS):
                    merged[kind].append(item)
    return merged


def is_set(preferences: dict) -> bool:
    return any(preferences.get(kind) for kind in KINDS)


def describe(preferences: dict) -> str:
    parts = []
    if preferences["allergies"]:
        parts.append("allergies: " + ", ".join(preferences["allergies"]))
    if preferences["exclusions"]:
        parts.append("no " + ", ".join(preferences["exclusions"]))
    if preferences["diets"]:
        parts.append("diet: " + ", ".join(preferences["diets"]))
    return "; ".join(parts)


def search_filters(preferences: dict) -> dict[str, str]:
    """Spoonacular complexSearch parameters. Results are still checked with find_conflict."""
    intolerances, excluded = [], []
    for item in preferences["allergies"]:
        if item in _INTOLERANCES:
            intolerances += _INTOLERANCES[item]
        else:
            excluded.append(item)
    excluded += preferences["exclusions"]
    diets = []
    for diet in preferences["diets"]:
        groups, api_name = _DIETS[diet]
        if api_name:
            diets.append(api_name)
        if diet == "dairy free":
            intolerances.append("Dairy")
        if diet == "halal":
            excluded += ["pork", "bacon", "ham", "wine", "beer"]
    params = {
        "intolerances": ",".join(dict.fromkeys(intolerances)),
        "excludeIngredients": ",".join(dict.fromkeys(excluded)),
        "diet": ",".join(dict.fromkeys(diets)),
    }
    return {name: value for name, value in params.items() if value}


def _word_pattern(words: list[str]) -> str:
    forms = []
    for word in words:
        word = re.escape(word)
        forms.append(rf"{word[:-1]}(?:y|ies)" if word.endswith("y") else rf"{word}(?:s|es)?")
    return rf"\b(?:{'|'.join(sorted(forms, key=len, reverse=True))})\b"


@lru_cache(maxsize=2048)
def _patterns(item: str) -> tuple[tuple[re.Pattern, re.Pattern | None], ...]:
    if item in _COMPOSITES:
        return tuple(p for part in _COMPOSITES[item] for p in _patterns(part))
    if item in _GROUPS:
        words, lookalikes = _GROUPS[item]
        match = _word_pattern(words.split("|"))
    else:
        names = next((s for s in _SYNONYMS if item in s), {item})
        match, lookalikes = _word_pattern(sorted(names)), ""
    name = re.escape(item)
    # "peanut-free", "without peanuts" and "instead of peanut butter" are not peanuts.
    ignore = rf"\b{name}[- ]free\b|\b(?:without|instead of|free of|free from|no) (?:any )?{match}"
    if lookalikes:
        ignore = rf"\b(?:{lookalikes})\b|{ignore}"
    return ((re.compile(match), re.compile(ignore)),)


def _contains(item: str, texts: list[str]) -> bool:
    for match, ignore in _patterns(item):
        for text in texts:
            # A separator, not a space, so words either side can't join into a new phrase.
            if match.search(ignore.sub(" | ", text)):
                return True
    return False


def _checked_title(recipe: dict) -> str:
    """AI titles are shown without "-free" claims, which would make "Bread" look like wheat."""
    return recipe.get("fullTitle") or recipe.get("title") or ""


def find_conflict(recipe: dict, preferences: dict) -> str | None:
    """Say why a recipe can't be shown, or None if nothing listed conflicts."""
    if not is_set(preferences):
        return None
    ingredients = [_plain(i) for i in recipe.get("ingredients") or [] if str(i).strip()]
    if not ingredients:
        return "it has no ingredient list to check"
    title = [_plain(_checked_title(recipe))]
    steps = [_plain(s) for s in recipe.get("steps") or []]
    for item in preferences["allergies"]:
        # Steps can mention ingredients the list leaves out.
        if _contains(item, ingredients + title + steps):
            return f"it lists or mentions {item}"
    for item in preferences["exclusions"]:
        if _contains(item, ingredients + title):
            return f"it lists {item}"
    for diet in preferences["diets"]:
        if any(_contains(group, ingredients) for group in _DIETS[diet][0]):
            return f"it doesn't fit a {diet} diet"
    return None


def find_title_conflict(recipe: dict, preferences: dict) -> str | None:
    """For saved cards, where only the title may be stored."""
    title = [_plain(_checked_title(recipe))]
    for item in preferences["allergies"] + preferences["exclusions"]:
        if _contains(item, title):
            return f"it mentions {item}"
    return None
