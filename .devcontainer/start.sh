#!/usr/bin/env bash
# Starts the demo. A codespace runs this each time it starts. On Mac and Linux you run it yourself.
set -euo pipefail
cd "$(dirname "$0")/.."

for _ in $(seq 60); do docker info >/dev/null 2>&1 && break; sleep 1; done
docker info >/dev/null 2>&1 || { echo "Docker is not running. Start it, then run this again: bash .devcontainer/start.sh"; exit 1; }

[ -f .env ] || cp .env.example .env

echo "Starting ResourceHub. The first time takes several minutes."
docker compose up -d --build || { docker compose logs --tail 5 starting-data; exit 1; }

for _ in $(seq 120); do
  if curl -sf --noproxy localhost -o /dev/null http://localhost:8000; then
    echo
    echo "ResourceHub is ready on port 8000, and its inbox on port 8025."
    echo "In a codespace, open both in the PORTS tab. On your own computer: http://localhost:8000"
    echo "Sign in as nora@example.com or leo@example.com with the password demo-password"
    exit 0
  fi
  sleep 1
done
echo "The page does not answer yet. Look at: docker compose ps"
exit 1
