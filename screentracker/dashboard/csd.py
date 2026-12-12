"""Client-side window decorations, as GNOME apps draw them: no system title bar, the window
buttons sit in the app's own header bar, which also moves and maximizes the window."""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject, QSize, Qt
from PyQt6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from . import theme
from .adw import symbolic

_ICONS = {"minimize": "window-minimize", "maximize": "window-maximize", "close": "window-close"}
_TIPS = {"minimize": "Minimize", "maximize": "Maximize", "close": "Close"}


def button_order() -> list[str]:
    """The buttons the user put on the right in GNOME (Ubuntu default: minimize, maximize, close)."""
    # shortcut: left-side buttons (e.g. "close:") are moved to the right; mirror them if anyone asks
    out = theme._gsetting_ns("org.gnome.desktop.wm.preferences", "button-layout") or ":minimize,maximize,close"
    names = [n for side in out.split(":") for n in side.split(",")]
    return [n for n in names if n in _ICONS] or ["minimize", "maximize", "close"]


class WindowButtons(QWidget):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.win = window
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 0, 0)
        lay.setSpacing(12)
        self.buttons: dict[str, QPushButton] = {}
        for name in button_order():
            b = QPushButton()
            b.setObjectName("WinButton")
            b.setFixedSize(26, 26)
            b.setIconSize(QSize(14, 14))
            b.setToolTip(_TIPS[name])
            b.setAccessibleName(_TIPS[name])
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(getattr(self, f"_{name}"))
            lay.addWidget(b)
            self.buttons[name] = b
        self.repaint_icons()

    def repaint_icons(self):
        for name, b in self.buttons.items():
            icon = "window-restore" if name == "maximize" and self.win.isMaximized() else _ICONS[name]
            b.setIcon(symbolic(icon))

    def _minimize(self):
        self.win.showMinimized()

    def _maximize(self):
        self.win.showNormal() if self.win.isMaximized() else self.win.showMaximized()

    def _close(self):
        self.win.close()


class HeaderDrag(QObject):
    """Install on a header bar: dragging it moves the window, a double click maximizes."""

    def __init__(self, window):
        super().__init__(window)
        self.win = window

    def eventFilter(self, obj, ev):  # noqa: N802 - Qt API
        if ev.type() == QEvent.Type.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
            handle = self.win.windowHandle()
            if handle is not None:
                handle.startSystemMove()
            return True
        if ev.type() == QEvent.Type.MouseButtonDblClick and ev.button() == Qt.MouseButton.LeftButton:
            self.win.showNormal() if self.win.isMaximized() else self.win.showMaximized()
            return True
        return False


_EDGE = 5
_GRIPS = {
    "l": (Qt.Edge.LeftEdge, Qt.CursorShape.SizeHorCursor),
    "r": (Qt.Edge.RightEdge, Qt.CursorShape.SizeHorCursor),
    "t": (Qt.Edge.TopEdge, Qt.CursorShape.SizeVerCursor),
    "b": (Qt.Edge.BottomEdge, Qt.CursorShape.SizeVerCursor),
    "tl": (Qt.Edge.TopEdge | Qt.Edge.LeftEdge, Qt.CursorShape.SizeFDiagCursor),
    "br": (Qt.Edge.BottomEdge | Qt.Edge.RightEdge, Qt.CursorShape.SizeFDiagCursor),
    "tr": (Qt.Edge.TopEdge | Qt.Edge.RightEdge, Qt.CursorShape.SizeBDiagCursor),
    "bl": (Qt.Edge.BottomEdge | Qt.Edge.LeftEdge, Qt.CursorShape.SizeBDiagCursor),
}


class _Grip(QWidget):
    def __init__(self, window, edges, cursor):
        super().__init__(window)
        self.win, self.edges = window, edges
        self.setCursor(cursor)

    def mousePressEvent(self, ev):  # noqa: N802 - Qt API
        handle = self.win.windowHandle()
        if ev.button() == Qt.MouseButton.LeftButton and handle is not None:
            handle.startSystemResize(self.edges)


class ResizeGrips:
    """Thin invisible strips along the window edges that resize it (there is no system frame)."""

    def __init__(self, window):
        self.win = window
        self.grips = {k: _Grip(window, e, c) for k, (e, c) in _GRIPS.items()}

    def place(self):
        w, h, e, c = self.win.width(), self.win.height(), _EDGE, _EDGE * 3
        geo = {"l": (0, c, e, h - 2 * c), "r": (w - e, c, e, h - 2 * c), "t": (c, 0, w - 2 * c, e),
               "b": (c, h - e, w - 2 * c, e), "tl": (0, 0, c, c), "tr": (w - c, 0, c, c),
               "bl": (0, h - c, c, c), "br": (w - c, h - c, c, c)}
        maximized = self.win.isMaximized() or self.win.isFullScreen()
        for k, g in self.grips.items():
            g.setGeometry(*geo[k])
            g.setVisible(not maximized)
            g.raise_()
