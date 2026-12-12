from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from ..context import Context

CLAMP = 900  # content column width, like GNOME's AdwClamp


class Page(QWidget):
    """A header bar with a centred title, then a scrollable centred column."""

    title = ""
    refresh_on_settings = True  # pages with their own editors manage refreshes themselves

    def __init__(self, ctx: Context, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("Page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        bar = QFrame()
        bar.setObjectName("HeaderBar")
        bar.setFixedHeight(52)
        grid = QGridLayout(bar)
        grid.setContentsMargins(10, 6, 10, 6)
        self.header_start = QHBoxLayout()
        self.header_start.setSpacing(6)
        self.header = QHBoxLayout()  # end of the bar
        self.header.setSpacing(6)
        self.h1 = QLabel(self.title)
        self.h1.setObjectName("HeaderTitle")
        start, end = QWidget(), QWidget()
        start.setLayout(self.header_start)
        end.setLayout(self.header)
        for lay in (self.header_start, self.header):
            lay.setContentsMargins(0, 0, 0, 0)
        grid.addWidget(start, 0, 0, Qt.AlignmentFlag.AlignLeft)
        grid.addWidget(self.h1, 0, 1, Qt.AlignmentFlag.AlignCenter)
        grid.addWidget(end, 0, 2, Qt.AlignmentFlag.AlignRight)
        self.header_bar = bar
        self.window_slot = QHBoxLayout()  # the main window puts its buttons here
        self.window_slot.setContentsMargins(0, 0, 0, 0)
        grid.addLayout(self.window_slot, 0, 3)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)
        outer.addWidget(bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        inner = QWidget()
        inner.setObjectName("Clamp")
        scroll.setWidget(inner)
        row = QHBoxLayout(inner)
        row.setContentsMargins(24, 0, 24, 0)
        column = QWidget()
        column.setObjectName("Clamp")
        column.setMaximumWidth(CLAMP)
        row.addStretch()
        row.addWidget(column, 100)
        row.addStretch()
        self.body = QVBoxLayout(column)
        self.body.setContentsMargins(0, 26, 0, 40)
        self.body.setSpacing(28)

    def refresh(self) -> None:  # pragma: no cover - overridden
        pass

    def is_live(self) -> bool:
        """True when the page shows data that changes while the tracker runs."""
        return False
