#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || { echo "Run ./setup.sh first."; exit 1; }
exec .venv/bin/python -m uvicorn backend.main:app --reload --reload-dir backend --reload-dir db --port 8000
