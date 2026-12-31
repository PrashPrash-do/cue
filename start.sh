#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "Python 3.10 or newer is needed. Install it from python.org, then run this again."
  exit 1
fi

if [ ! -d .venv ]; then
  "$PY" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate

if [ ! -f .venv/.cue-deps ] || [ requirements-desktop.txt -nt .venv/.cue-deps ] || [ requirements.txt -nt .venv/.cue-deps ]; then
  python -m pip install --quiet --upgrade pip
  if ! python -m pip install --quiet -r requirements-desktop.txt; then
    echo "Could not install the desktop-control packages. Installing the core packages only."
    echo "Demo and typed tasks still work. See README.md for the Linux packages needed for desktop control."
    python -m pip install --quiet -r requirements.txt
  fi
  touch .venv/.cue-deps
fi

exec python -m cue "$@"
