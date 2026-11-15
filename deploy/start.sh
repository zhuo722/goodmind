#!/bin/bash
# Start the backend on localhost, wait until it is healthy, then serve the frontend on $PORT.
# If either process exits, stop the container so the platform restarts it.
set -euo pipefail

cd /workspace
uvicorn app.main:app --host 127.0.0.1 --port "${BACKEND_PORT}" --proxy-headers --forwarded-allow-ips=127.0.0.1 &
backend=$!

for _ in $(seq 1 90); do
  if python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:${BACKEND_PORT}/actuator/health', timeout=2)" 2>/dev/null; then
    break
  fi
  if ! kill -0 "$backend" 2>/dev/null; then
    echo "backend exited during startup" >&2
    exit 1
  fi
  sleep 1
done

node frontend/server.js &
frontend=$!

wait -n "$backend" "$frontend"
status=$?
kill "$backend" "$frontend" 2>/dev/null || true
exit "$status"
