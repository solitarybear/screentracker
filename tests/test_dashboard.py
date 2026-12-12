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


def test_date_picker_and_wheel_guard():
    from datetime import date

    from PyQt6.QtCore import QPoint, QPointF, Qt
    from PyQt6.QtGui import QWheelEvent

    from screentracker.common.demo import generate_demo_data
    from screentracker.dashboard import theme
    from screentracker.dashboard.app import MainWindow, WheelGuard
    from screentracker.dashboard.context import Context

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    guard = WheelGuard(app)
    app.installEventFilter(guard)
    try:
        app.setStyleSheet(theme.stylesheet(theme.set_theme("dark")))
        ctx = Context()
        generate_demo_data(ctx.db, days=5)
        win = MainWindow(ctx)
        win.show()
        picker = win.pages[0][1].date_edit
        cal = picker.calendarWidget()
        assert cal.verticalHeaderFormat() == cal.VerticalHeaderFormat.NoVerticalHeader
        assert picker.maximumDate().toPyDate() == date.today()

        # an unfocused number box ignores the wheel (the page scrolls instead)
        goals = next(p for _n, p in win.pages if type(p).__name__ == "GoalsPage")
        win.show_page(win.pages.index(next(x for x in win.pages if x[1] is goals)))
        app.processEvents()
        before = goals.goal.value()
        ev = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, -120), Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        QtWidgets.QApplication.sendEvent(goals.goal, ev)
        assert goals.goal.value() == before
        win.close()
    finally:
        app.removeEventFilter(guard)
