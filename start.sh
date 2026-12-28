#!/usr/bin/env bash
# Start the backend and frontend together. Ctrl+C stops both.
set -um  # -m gives each server its own process group, so all of its children stop too.
cd "$(dirname "$0")" || exit 1

[ -x .venv/bin/python ] && [ -d frontend/node_modules ] || { echo "Run ./setup.sh first."; exit 1; }
.venv/bin/python - <<'PY' || exit 1
import socket, sys
for port in (8000, 5173):
    for host in ("127.0.0.1", "::1"):
        try:
            socket.create_connection((host, port), 1).close()
        except OSError:
            continue
        sys.exit(f"Port {port} is already in use. Stop whatever is using it and try again.")
PY

pids=()
stop() {
  trap - EXIT INT TERM HUP
  for pid in "${pids[@]}"; do kill -- "-$pid" 2>/dev/null; done
  # Wait for every process to go, so the ports are free to start again. Force it after 5 seconds.
  for pid in "${pids[@]}"; do
    for _ in {1..50}; do
      kill -0 -- "-$pid" 2>/dev/null || continue 2
      sleep 0.1
    done
    kill -KILL -- "-$pid" 2>/dev/null
  done
}
trap stop EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

./start_backend.sh </dev/null & pids+=($!)
./start_frontend.sh </dev/null & pids+=($!)
echo "Starting RecipeAI at http://localhost:5173 (Ctrl+C to stop)"

wait -n
echo "One of the servers stopped, so both are shutting down. See the messages above."
exit 1
