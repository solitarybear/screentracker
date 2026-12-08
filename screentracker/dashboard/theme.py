"""Colours and Qt style sheet for the dashboard (dark and light)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str
    sidebar: str
    surface: str
    surface2: str
    border: str
    text: str
    muted: str
    faint: str
    accent: str
    accent_text: str
    good: str
    warn: str
    bad: str
    grid: str
    idle: str


DARK = Theme(
    name="dark", bg="#0f1117", sidebar="#0b0d12", surface="#171a23", surface2="#1f2330",
    border="#262b3a", text="#e6e9f2", muted="#9aa3b8", faint="#5d6680", accent="#5b8cff",
    accent_text="#ffffff", good="#22c55e", warn="#f59e0b", bad="#ef4444", grid="#232838",
    idle="#3a4154",
)

LIGHT = Theme(
    name="light", bg="#f4f6fb", sidebar="#ffffff", surface="#ffffff", surface2="#f0f2f8",
    border="#e3e7f0", text="#161a26", muted="#5f6880", faint="#9aa2b6", accent="#3b6cf6",
    accent_text="#ffffff", good="#16a34a", warn="#d97706", bad="#dc2626", grid="#eceff5",
    idle="#cfd5e2",
)

_current = DARK


def current() -> Theme:
    return _current


def set_theme(name: str) -> Theme:
    global _current
    _current = LIGHT if name == "light" else DARK
    return _current


def stylesheet(t: Theme) -> str:
    return f"""
* {{ font-family: 'Inter', 'Ubuntu', 'Cantarell', sans-serif; font-size: 13px; color: {t.text}; }}
QMainWindow, QWidget#Root {{ background: {t.bg}; }}
QWidget#Page {{ background: {t.bg}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QFrame#Sidebar {{ background: {t.sidebar}; border-right: 1px solid {t.border}; }}
QLabel#Brand {{ font-size: 17px; font-weight: 700; }}
QLabel#BrandSub {{ color: {t.faint}; font-size: 11px; }}
QPushButton#Nav {{
    text-align: left; padding: 9px 14px; border: none; border-radius: 9px;
    background: transparent; color: {t.muted}; font-weight: 500;
}}
QPushButton#Nav:hover {{ background: {t.surface2}; color: {t.text}; }}
QPushButton#Nav:checked {{ background: {t.surface2}; color: {t.text}; font-weight: 600; }}
QFrame#Card {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 14px; }}
QFrame#Banner {{ background: {t.surface}; border: 1px solid {t.warn}; border-radius: 12px; }}
QLabel#H1 {{ font-size: 22px; font-weight: 700; }}
QLabel#H2 {{ font-size: 14px; font-weight: 650; }}
QLabel#Muted {{ color: {t.muted}; }}
QLabel#Faint {{ color: {t.faint}; font-size: 12px; }}
QLabel#StatLabel {{ color: {t.muted}; font-size: 12px; }}
QLabel#StatValue {{ font-size: 24px; font-weight: 700; }}
QLabel#StatSub {{ color: {t.faint}; font-size: 12px; }}
QLabel#Good {{ color: {t.good}; font-size: 12px; }}
QLabel#Bad {{ color: {t.bad}; font-size: 12px; }}
QPushButton {{
    background: {t.surface2}; border: 1px solid {t.border}; border-radius: 8px;
    padding: 6px 14px;
}}
QPushButton:hover {{ border-color: {t.accent}; }}
QPushButton:pressed {{ background: {t.border}; }}
QPushButton:disabled {{ color: {t.faint}; }}
QPushButton#Primary {{ background: {t.accent}; color: {t.accent_text}; border: none; font-weight: 600; }}
QPushButton#Primary:hover {{ background: {t.accent}; border: 1px solid {t.text}; }}
QPushButton#Danger {{ color: {t.bad}; }}
QPushButton#Seg {{ border-radius: 7px; padding: 5px 12px; background: transparent; border: 1px solid transparent; color: {t.muted}; }}
QPushButton#Seg:checked {{ background: {t.surface2}; border: 1px solid {t.border}; color: {t.text}; font-weight: 600; }}
QPushButton#Icon {{ padding: 4px 10px; font-size: 15px; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QPlainTextEdit {{
    background: {t.surface2}; border: 1px solid {t.border}; border-radius: 8px; padding: 5px 8px;
    selection-background-color: {t.accent};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus {{ border-color: {t.accent}; }}
QComboBox QAbstractItemView {{ background: {t.surface}; border: 1px solid {t.border}; selection-background-color: {t.accent}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {t.faint}; background: {t.surface2}; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border-color: {t.accent}; }}
QTableView, QTableWidget, QListWidget {{
    background: {t.surface}; border: 1px solid {t.border}; border-radius: 10px;
    gridline-color: {t.grid}; alternate-background-color: {t.surface2};
    selection-background-color: {t.accent}; selection-color: {t.accent_text};
}}
QHeaderView::section {{
    background: {t.surface}; color: {t.muted}; border: none; border-bottom: 1px solid {t.border};
    padding: 6px; font-weight: 600;
}}
QTableCornerButton::section {{ background: {t.surface}; border: none; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {t.muted}; padding: 8px 16px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {t.text}; border-bottom: 2px solid {t.accent}; font-weight: 600; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t.border}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t.faint}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t.border}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {t.surface2}; color: {t.text}; border: 1px solid {t.border}; padding: 6px; border-radius: 6px; }}
QProgressBar {{ background: {t.surface2}; border: none; border-radius: 5px; height: 10px; text-align: center; font-size: 1px; color: transparent; }}
QProgressBar::chunk {{ background: {t.accent}; border-radius: 5px; }}
QMenu {{ background: {t.surface}; border: 1px solid {t.border}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t.accent}; color: {t.accent_text}; }}
QCalendarWidget QWidget {{ alternate-background-color: {t.surface2}; }}
"""
