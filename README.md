# 🧑‍🍳 RecipeAI — Conversational Recipe Chatbot

A full-stack conversational chatbot that helps you discover, understand, and cook recipes — powered by **LangChain**, **LangGraph**, **FastAPI**, and **React (Vite + Tailwind)** with persistent chat history in a database.

This project showcases how to integrate **LLMs** with **external APIs** (_Spoonacular_) for real-world data enrichment and present it through a modern, elegant chat interface.

---

## 📸 Screenshots

### Pick what's in your kitchen

![Start screen with chicken and rice picked from lists of ingredients](docs/screenshots/start.png)

### Get recipes you can cook from

![List of chats beside a reply recommending three chicken and rice recipes, with numbered cards showing photos, time, servings and nutrition](docs/screenshots/recipes.jpg)

### AI-written recipes when the library has none

![Aloo paratha recipe card labelled "AI-written, not tested", with a saved peanut allergy shown above the message box](docs/screenshots/ai-recipe.png)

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
│   ├── main.py           # FastAPI routes and reply streaming
│   ├── agent.py          # LangGraph workflow (plan → recipes → LLM reply)
│   ├── preferences.py    # Allergy, exclusion and diet checks
│   ├── chats.py          # Chats, messages and saved limits per owner
│   ├── sessions.py       # Private browser sessions
│   ├── accounts.py       # Optional Google sign-in
│   ├── limits.py         # Rate limits and daily API budget
│   ├── spoonacular.py    # Spoonacular client and error handling
│   └── config.py         # Settings from .env
├── db/                   # SQLAlchemy engine, models, automatic upgrades
├── frontend/             # React + Vite + Tailwind
├── tests/                # Offline backend tests (voice tests are in frontend/tests/)
├── docs/screenshots/     # Images used in this README
├── .env.example          # Copy to .env and add your keys
├── requirements.in       # Direct dependencies
├── requirements.txt      # Pinned versions, generated from requirements.in
└── setup.sh, start.sh, start_backend.sh, start_frontend.sh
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

- **Voice**
  Speak a message with the microphone button, then check the words and send it yourself. Open a
  recipe's steps and choose "Read steps aloud" to hear them all in order. Use previous, repeat, next
  and stop to move around. See [browser support](#voice-support).

- **Hybrid Intelligence**
  Uses **Spoonacular API** for factual data and **LLM** for natural, context-aware responses.

- **Allergies and Diets**
  Mention an allergy, an ingredient to avoid or a diet once and it applies to all your chats until
  you clear it. A maximum time applies to one request. Limits are sent to Spoonacular's filters,
  and every recipe's ingredients are checked again, including AI-written ones. These checks can
  miss things, so always read the labels.

- **Separate Chats and Live Replies**
  Start, switch between and delete chats. Recipe cards appear first, then the reply as it is
  written. Follow-ups like "the first one" use only the current chat, and the bot asks which
  recipe you mean when it can't tell.

- **Similar Recipes**
  Load similar recipes from a library card. They count towards the daily API budget and are checked
  against your saved limits.

- **AI-Written Backup Recipes**
  When Spoonacular has no match, is unavailable or its quota runs out, the AI writes a recipe. The card is
  labelled "AI-written, not tested" and its nutrition is marked as an estimate. Claims like
  "peanut-free" are removed from its title, because nobody has verified them.

- **Private Chat History**
  Each browser sees only its own chats, for 90 days after their last message. No account needed.

- **Optional Google Sign-in**
  Sign in to see the same chats and limits on every device.

- **Agent Graph**
  Built with **LangGraph**: plan the request, find recipes, then write the reply.

---

## ⚙️ Setup & Installation

You need Python 3.10+ and Node.js 20.19+ or 22.12+. From the project root:

```bash
./setup.sh             # installs everything, creates .env and the database
# add GROQ_API_KEY and SPOONACULAR_API_KEY to .env
./start.sh             # starts both; open http://localhost:5173, Ctrl+C to stop
```

To run them in separate terminals, use `./start_backend.sh` and `./start_frontend.sh`.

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

After updating the code, run `./setup.sh` again to install new dependencies. The database is
upgraded when the backend starts, and existing messages are kept in one chat per browser.

To update Python dependencies, edit `requirements.in` and run
`uv pip compile --universal --python-version 3.10 --upgrade requirements.in -o requirements.txt`.

### Google sign-in (optional)

The app works without this, and hides the button until all three settings are present.

1. In the [Google Cloud console](https://console.cloud.google.com/), open Google Auth Platform and
   fill in the consent screen. While the app is in testing, add each user as a test user.
2. Create an OAuth client of type **Web application**.
3. Add `http://localhost:8000/auth/google/callback` as an authorized redirect URI. In production,
   use your own HTTPS address. It must match `GOOGLE_REDIRECT_URL` exactly.
4. Add these to `.env` and restart the backend:

```bash
GOOGLE_CLIENT_ID=your_client_id
GOOGLE_CLIENT_SECRET=your_client_secret
GOOGLE_REDIRECT_URL=http://localhost:8000/auth/google/callback
```

Open the app at `http://localhost:5173`, not `127.0.0.1`, so the sign-in cookies match. If the
interface runs elsewhere, set `FRONTEND_URL`.

### Voice support

Voice uses the browser's own speech features, so it needs no setup or keys. Support varies by
browser: each control is hidden where its feature is missing, and the voices available depend on
the device. The microphone needs your permission, and works only over HTTPS or on `localhost`.

**Privacy:** some browsers, including Chrome, send microphone audio to their own speech service to
turn it into text. RecipeAI itself never receives or stores the audio, only the messages you send.

---

## 🧠 Example Usage

You can ask:

- “Give me a recipe for chicken with rice”
- “How can I make something with chickpeas and onions?”
- “Show me healthy breakfast options”
- “How long does the second one take?”
- “I'm allergic to peanuts. Dinner in under 30 minutes?”

The bot replies with:

- Recipe cards you can cook from
- Images
- Nutrition facts
- Links to the original recipes

---

## 🧩 API Endpoints

| Method   | Endpoint                       | Description                                                  |
| -------- | ------------------------------ | ------------------------------------------------------------ |
| `GET`    | `/`                            | Health check                                                 |
| `POST`   | `/chat`                        | Send a message; the reply streams as one JSON event per line |
| `GET`    | `/chats`                       | List your chats                                              |
| `GET`    | `/chats/{chat_id}`             | A chat's messages                                            |
| `DELETE` | `/chats/{chat_id}`             | Delete a chat                                                |
| `GET`    | `/preferences`                 | Saved allergies, exclusions and diets                        |
| `DELETE` | `/preferences`                 | Clear one limit (`kind`, `value`) or all of them             |
| `GET`    | `/recipes/{recipe_id}`         | Reload details for a recipe in your chats                    |
| `GET`    | `/recipes/{recipe_id}/similar` | Similar recipes that fit your limits                         |
| `GET`    | `/me`                          | The signed-in user, and whether sign-in is set up            |
| `GET`    | `/auth/google`                 | Start Google sign-in                                         |
| `GET`    | `/auth/google/callback`        | Where Google returns to                                      |
| `POST`   | `/auth/sign-out`               | Sign out and start an empty session                          |
| `DELETE` | `/account`                     | Delete the account and all its data                          |

---

## 🔒 Limits, Storage & Deployment

- **Spoonacular terms:** only a recipe's ID, title and image URL may be stored. Saved cards reload
  their details on request. Caching needs Spoonacular's written permission, so it is off unless
  you set `RECIPE_CACHE_SECONDS` (3600 at most). The free plan also requires a backlink, which is
  in the app footer.
- **Account data:** signing in stores your Google account ID, email address and name, with your
  chats and saved limits. Your email is only shown in the account menu. Google's tokens are not
  stored. At sign-in, the browser's chats move to the account and limits from both are combined.
  Signing out starts an empty session. "Delete account" removes all of this data from the database.
- **Expiry:** a chat can't be opened 90 days after its last message, signed in or not. Expired
  chats are hidden, not erased; deleting a chat or account erases it.
- **Limits:** requests are limited per user or session and per IP address, and `SPOONACULAR_DAILY_POINTS`
  caps the total daily spend. The rate limits are held in memory, so run a single server process.
- **Production:** serve over HTTPS and set `COOKIE_SECURE=true`. Behind a proxy, configure
  uvicorn's `--forwarded-allow-ips`, or every visitor will share one IP limit.

See `.env.example` for all settings.

---

## 🧪 Testing

```bash
.venv/bin/python -m pytest       # backend
(cd frontend && npm test)        # voice features
```

Tests use fake API replies, fake speech features and a temporary database, so they need no keys or
microphone and use no quota.

---

## 🚀 Project Status

Project status: complete. No new features are planned.

---

## 🧑‍🍳 Credits

Built with ❤️ using
**FastAPI**, **LangChain**, **LangGraph**, **React**, and **Tailwind CSS**
by a developer who loves both code and good food 🍽️.

---
