#!/usr/bin/env bash
# Removes the service, launcher and GNOME extension. Your data in ~/.local/share/ScreenTracker is kept.
set -euo pipefail
cd "$(dirname "$0")/.."
.venv/bin/python -m screentracker uninstall
