"""Entry point for the Windows build (PyInstaller): ScreenTracker.exe [command], the dashboard by default."""

import sys

from screentracker.cli import main

if __name__ == "__main__":
    sys.exit(main())
