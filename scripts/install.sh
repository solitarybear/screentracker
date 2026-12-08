#!/usr/bin/env bash
# One-shot per-user install: venv, dependencies, GNOME extension, autostart, launcher.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -e .
.venv/bin/python -m screentracker setup "$@"
echo
echo "Done. Open 'ScreenTracker' from your app grid, or run: .venv/bin/screentracker"
