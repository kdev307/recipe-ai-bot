# 🧑‍🍳 RecipeAI — Conversational Recipe Chatbot

A full-stack conversational chatbot that helps you discover, understand, and cook recipes — powered by **LangChain**, **LangGraph**, **FastAPI**, and **React (Vite + Tailwind)** with persistent chat history in a database.

This project showcases how to integrate **LLMs** with **external APIs** (_Spoonacular_) for real-world data enrichment and present it through a modern, elegant chat interface.

---

## 📸 Screenshots

### Pick what's in your kitchen

![Start screen with chicken and rice picked from lists of ingredients](docs/screenshots/start.png)

### Get recipes you can cook from

![Chat reply recommending three chicken and rice recipes, with numbered cards showing photos, time, servings and nutrition](docs/screenshots/recipes.jpg)

### AI-written recipes when the library has none

![Aloo paratha recipe card labelled "AI-written, not tested", with ingredients to tick off](docs/screenshots/ai-recipe.png)

### On a phone

<img src="docs/screenshots/phone.jpg" alt="Recipe cards stacked in the phone layout" width="300" />

_Library recipes and photos in these screenshots are from [Foodista](https://www.foodista.com), via the [spoonacular API](https://spoonacular.com/food-api)._

---

## 🏗️ Tech Stack

| Layer           | Technology                                 |
| --------------- | ------------------------------------------ |
| **Frontend**    | React 18 + Vite + Tailwind CSS             |
| **Backend**     | FastAPI                                    |
| **AI/Logic**    | LangChain + LangGraph + Groq (GPT-OSS 120B by default) |
| **Data Source** | Spoonacular API                            |
| **Database**    | SQLite (default) or PostgreSQL             |
| **Language**    | Python 3.10+                               |

---

## 📁 Project Structure

```
├── backend/
│   ├── main.py           # FastAPI routes
│   ├── agent.py          # LangGraph workflow (plan → recipes → LLM reply)
│   ├── sessions.py       # Private browser sessions
│   ├── limits.py         # Rate limits and daily API budget
│   ├── spoonacular.py    # Spoonacular client and error handling
│   └── config.py         # Settings from .env
├── db/                   # SQLAlchemy engine, models, table setup
├── frontend/             # React + Vite + Tailwind
├── tests/                # Offline backend tests
├── docs/screenshots/     # Images used in this README
├── .env.example          # Copy to .env and add your keys
├── requirements.in       # Direct dependencies
├── requirements.txt      # Pinned versions, generated from requirements.in
└── setup.sh, start_backend.sh, start_frontend.sh
```

---

## ✨ Features

- **Conversational Recipe Discovery**
  Chat naturally — ask “something with chickpeas and onions” or “a quick chicken with rice dinner”.

- **Rich Recipe Details**
  The bot retrieves:

  - Full ingredient list
  - Step-by-step cooking instructions
  - Nutrition facts (calories, protein, carbs, fat)
  - Prep time and servings

- **Made for the Kitchen**
  Tap the ingredients you have to get suggestions. Numbered recipe cards show time, servings and
  nutrition, with ingredients you can tick off and steps you can open while cooking. Works on
  phones, and offers a retry when something goes wrong.

- **Hybrid Intelligence**
  Uses **Spoonacular API** for factual data and **LLM** for natural, context-aware responses.

- **Follow-up Questions**
  Understands messages like "the first one" from the last few turns.

- **AI-Written Backup Recipes**
  When Spoonacular has no match or its quota runs out, the AI writes a recipe. The card is
  labelled "AI-written, not tested" and its nutrition is marked as an estimate.

- **Private Chat History**
  Each browser sees only its own chats, for 90 days after its last message. No login needed.

- **Extensible Agent Graph**
  Built with **LangGraph**, so you can easily add more tools (e.g., restaurant finder, calorie calculator, wine pairing).

---

## ⚙️ Setup & Installation

You need Python 3.10+ and Node.js 20.19+ or 22.12+. From the project root:

```bash
./setup.sh             # installs everything, creates .env and the database
# add GROQ_API_KEY and SPOONACULAR_API_KEY to .env
./start_backend.sh     # http://localhost:8000
./start_frontend.sh    # http://localhost:5173 (second terminal)
```

### Manual setup

Run the Python commands from the project root, not from `backend/`:

```bash
cp .env.example .env   # then add your keys
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn backend.main:app --reload --port 8000
```

```bash
cd frontend && npm ci && npm run dev
```

To update Python dependencies, edit `requirements.in` and run
`uv pip compile --universal --python-version 3.10 --upgrade requirements.in -o requirements.txt`.

---

## 🧠 Example Usage

You can ask:

- “Give me a recipe for chicken with rice”
- “How can I make something with chickpeas and onions?”
- “Show me healthy breakfast options”
- “How long does the second one take?”

The bot replies with:

- Recipe cards you can cook from
- Images
- Nutrition facts
- Links to the original recipes

---

## 🧩 API Endpoints

| Method | Endpoint                   | Description                                         |
| ------ | -------------------------- | --------------------------------------------------- |
| `GET`  | `/`                        | Health check                                        |
| `GET`  | `/history`                 | This browser's saved chats                          |
| `GET`  | `/recipes/{recipe_id}`     | Reload details for a recipe in this browser's chats |
| `POST` | `/chat`                    | Send a message and receive LLM + API-enhanced reply |

---

## 🔒 Limits, Storage & Deployment

- **Spoonacular terms:** only a recipe's ID, title and image URL may be stored. Saved cards reload
  their details on request. Caching needs Spoonacular's written permission, so it is off unless
  you set `RECIPE_CACHE_SECONDS` (3600 at most). The free plan also requires a backlink, which is
  in the app footer.
- **Limits:** requests are limited per session and per IP address, and `SPOONACULAR_DAILY_POINTS`
  caps the total daily spend. The rate limits are held in memory, so run a single server process.
- **Production:** serve over HTTPS and set `COOKIE_SECURE=true`. Behind a proxy, configure
  uvicorn's `--forwarded-allow-ips`, or every visitor will share one IP limit.

See `.env.example` for all settings.

---

## 🧪 Testing

```bash
.venv/bin/python -m pytest
```

Tests use fake API replies and a temporary database, so they need no keys and use no quota.

---

## 🚀 Future Enhancements

- 🔄 Real-time streaming responses
- 🧭 Multi-agent routing (nutrition analyzer, meal planner, etc.)
- 🧑‍💻 User authentication
- ☁️ Cloud deployment with Docker & Gunicorn
- 🎙️ Voice input/output

---

## 🧑‍🍳 Credits

Built with ❤️ using
**FastAPI**, **LangChain**, **LangGraph**, **React**, and **Tailwind CSS**
by a developer who loves both code and good food 🍽️.

---
