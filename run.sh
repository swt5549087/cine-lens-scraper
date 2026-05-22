#!/bin/bash
# B&H Cine Lens Daily Scraper - run.sh
# Usage: ./run.sh
# This script handles proxy bypass for Feishu API calls.

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_PYTHON="$SCRIPT_DIR/venv/bin/python"

# Bypass system proxy (Clash/Xray etc.)
export http_proxy=""
export https_proxy=""
export HTTP_PROXY=""
export HTTPS_PROXY=""
export all_proxy=""
export ALL_PROXY=""
export no_proxy="*"

if [ ! -f "$VENV_PYTHON" ]; then
    echo "Virtual environment not found. Run: python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt && playwright install chromium"
    exit 1
fi

cd "$SCRIPT_DIR"
exec "$VENV_PYTHON" main.py "$@"
