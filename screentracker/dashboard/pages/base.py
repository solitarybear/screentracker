from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from ..context import Context


class Page(QWidget):
    """Scrollable page with a header row."""

    title = ""
    refresh_on_settings = True  # pages with their own editors manage refreshes themselves

    def __init__(self, ctx: Context, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("Page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        inner = QWidget()
        inner.setObjectName("Page")
        scroll.setWidget(inner)
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(36, 28, 36, 36)
        self.body.setSpacing(18)
        self.header = QHBoxLayout()
        self.header.setSpacing(8)
        self.h1 = QLabel(self.title)
        self.h1.setObjectName("H1")
        self.header.addWidget(self.h1)
        self.header.addStretch()
        self.body.addLayout(self.header)

    def refresh(self) -> None:  # pragma: no cover - overridden
        pass

    def is_live(self) -> bool:
        """True when the page shows data that changes while the tracker runs."""
        return False
