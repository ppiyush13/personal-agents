#!/usr/bin/env bash
# One-shot setup: python deps, a browser, an .env file, and the event tooling.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== python deps =="
uv sync

echo "== playwright chromium =="
uv run playwright install chromium

if [ ! -f .env ]; then
  cp .env.example .env
  echo "created .env from .env.example — add your keys"
fi

echo "== optional CLIs =="
if ! command -v smolvm >/dev/null 2>&1; then
  echo "installing smolvm (smol machines local microVMs)"
  curl -fsSL https://smolmachines.com/install.sh | bash || echo "smolvm install skipped"
fi
if ! command -v notte >/dev/null 2>&1; then
  echo "installing notte CLI"
  curl -fsSL https://notte.cc/install-cli.sh | sh || echo "notte install skipped"
fi
if ! command -v traceroot >/dev/null 2>&1; then
  echo "installing traceroot CLI"
  npm install -g traceroot-cli || echo "traceroot install skipped"
fi

echo "== done =="
uv run pa doctor
