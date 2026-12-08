"""Smoke test: every dashboard page builds and refreshes on demo data (offscreen)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")


def test_all_pages_render():
    from screentracker.common.demo import generate_demo_data
    from screentracker.dashboard import theme
    from screentracker.dashboard.app import MainWindow
    from screentracker.dashboard.context import Context

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    ctx = Context()
    generate_demo_data(ctx.db, days=10)
    for name in ("dark", "light"):
        app.setStyleSheet(theme.stylesheet(theme.set_theme(name)))
        win = MainWindow(ctx)
        for i in range(len(win.pages)):
            win.show_page(i)
            app.processEvents()
            assert not win.current_page().grab().isNull()
        win.close()
