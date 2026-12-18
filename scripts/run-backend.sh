#!/usr/bin/env bash
# Start the TVShuffle backend (macOS/Linux). First run creates backend/.venv.
set -euo pipefail
cd "$(dirname "$0")/../backend"
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -q -e .; }
exec .venv/bin/python -m app --host 0.0.0.0 --port 8000
