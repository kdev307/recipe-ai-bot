#!/usr/bin/env bash
# Install dependencies, create .env if missing, and prepare the database.
set -euo pipefail
cd "$(dirname "$0")"

command -v npm >/dev/null || { echo "npm not found. Install Node.js 20.19+ or 22.12+ and rerun."; exit 1; }

if command -v uv >/dev/null; then
  [ -d .venv ] || uv venv --python ">=3.10" .venv
  uv pip install --python .venv/bin/python -r requirements-dev.txt
else
  command -v python3 >/dev/null || { echo "Python 3.10+ not found."; exit 1; }
  if [ ! -x .venv/bin/pip ]; then
    python3 -m venv .venv || {
      echo "Could not create a virtual environment. On Debian/Ubuntu: sudo apt install python3-venv"
      exit 1
    }
  fi
  .venv/bin/pip install -r requirements-dev.txt
fi

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env. Add your API keys to it before starting."
fi

.venv/bin/python -m db.setup_db
(cd frontend && npm ci)

echo "Setup complete. Run ./start_backend.sh and ./start_frontend.sh in two terminals,"
echo "then open http://localhost:5173"
