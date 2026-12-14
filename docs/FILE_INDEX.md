# File index

- `screentracker/cli.py`: command line entry (`python -m screentracker`)
- `screentracker/tracker/`: `backends.py`, `daemon.py`, `notifier.py`
- `screentracker/database/db.py`: SQLite layer
- `screentracker/analytics/`: `categories.py`, `engine.py`
- `screentracker/dashboard/`: `app.py`, `context.py`, `theme.py`, `widgets.py`, `pages/`
- `screentracker/export/exporters.py`: CSV/JSON/XLSX/HTML/PDF
- `screentracker/config/`: `defaults.py` (categories and rules), `manager.py`
- `screentracker/installer.py`: extension, systemd service, launcher
- `screentracker/common/`: logging, time helpers, demo data
- `screentracker/resources/gnome-extension/`: GNOME Shell extension
- `screentracker/resources/icons/screentracker.svg`: app icon
- `scripts/install.sh`, `scripts/uninstall.sh`
- `packaging/screentracker.service.example`: generated systemd unit, for reference
- `tests/`: pytest suite
