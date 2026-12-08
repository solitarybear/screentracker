# Decisions

1. **GNOME Shell extension for window info.** On Wayland no other API exposes the focused window.
   The extension only answers local D-Bus calls (`GetFocused`, `ListWindows`).
2. **QtDBus instead of `gdbus` subprocesses.** About 0.6 ms per call, no process spawning at 1 Hz,
   and no new dependency (PyQt6 is needed for the GUI anyway).
3. **Plain `sqlite3`, no ORM.** Three small tables. The listed SQLAlchemy/Alembic/pandas/plotly
   dependencies were dropped to keep the install light.
4. **Categories at read time.** Rows store the raw app and title only, so re-categorising is instant
   and applies to history.
5. **Retroactive idle cut.** When the idle threshold is crossed, the preceding no-input period is moved
   from the active session into an idle session. This is more accurate than flipping state at the threshold.
6. **Charts with QPainter.** No QtCharts/matplotlib dependency, consistent theming, and fast.
7. **Separate daemon and GUI.** Tracking keeps running when the dashboard is closed. The GUI is read-only.
