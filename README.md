# 🧑‍🍳 RecipeAI — Conversational Recipe Chatbot

A full-stack conversational chatbot that helps you discover, understand, and cook recipes — powered by **LangChain**, **LangGraph**, **FastAPI**, and **React (Vite + Tailwind)** with persistent chat history in a database.

This project showcases how to integrate **LLMs** with **external APIs** (_Spoonacular_) for real-world data enrichment and present it through a modern, elegant chat interface.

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
│   ├── agent.py          # LangGraph workflow (search → LLM reply)
│   ├── spoonacular.py    # Spoonacular client and error handling
│   └── config.py         # Settings from .env
├── db/                   # SQLAlchemy engine, models, table setup
├── frontend/             # React + Vite + Tailwind
├── tests/                # Offline backend tests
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

- **Beautiful UI**
  A clean, modern chat interface built with Tailwind CSS — shows recipe cards with images, facts, and clickable links.

- **Hybrid Intelligence**
  Uses **Spoonacular API** for factual data and **LLM** for natural, context-aware responses.

- **Persistent Conversations**
  Stores user messages and bot replies in SQLite or PostgreSQL.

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

The bot replies with:

- Beautifully formatted recipe cards
- Images
- Nutrition facts
- Links to the original recipes

---

## 🧩 API Endpoints

| Method | Endpoint                   | Description                                         |
| ------ | -------------------------- | --------------------------------------------------- |
| `GET`  | `/`                        | Health check                                        |
| `GET`  | `/conversations/{user_id}` | Retrieve chat history                               |
| `POST` | `/chat`                    | Send a message and receive LLM + API-enhanced reply |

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
- ⚡ Redis caching for faster API lookups

---

## 🧑‍🍳 Credits

Built with ❤️ using
**FastAPI**, **LangChain**, **LangGraph**, **React**, and **Tailwind CSS**
by a developer who loves both code and good food 🍽️.

---
