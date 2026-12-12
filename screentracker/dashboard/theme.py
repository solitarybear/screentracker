"""Design tokens and Qt style sheet ("night slate + brass", plus a light "mist" variant)."""

from __future__ import annotations

from dataclasses import dataclass

FONT_STACK = "'Lato', 'Ubuntu', 'Cantarell', 'Noto Sans', sans-serif"


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str        # window background
    rail: str      # sidebar
    panel: str     # raised areas (charts, lists)
    panel2: str    # inputs, tracks, hover
    line: str      # hairlines
    text: str
    muted: str     # secondary text (AA on bg)
    faint: str     # axis labels, hints
    brass: str     # the one accent: now, goal, selection
    on_brass: str
    good: str
    bad: str
    idle: str


DARK = Theme(
    name="dark", bg="#121A21", rail="#0F161C", panel="#18232C", panel2="#203039", line="#263540",
    text="#E9EEF2", muted="#A3B1BD", faint="#6F8291", brass="#E2B04A", on_brass="#1A1406",
    good="#4CC38A", bad="#F07167", idle="#3A4A56",
)

LIGHT = Theme(
    name="light", bg="#EEF2F4", rail="#E4EAEE", panel="#FFFFFF", panel2="#E8EEF1", line="#D5DEE4",
    text="#15212B", muted="#4F6172", faint="#7F909E", brass="#A8741A", on_brass="#FFFFFF",
    good="#1F8F5A", bad="#C9463C", idle="#C3CED6",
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
* {{ font-family: {FONT_STACK}; font-size: 14px; color: {t.text}; }}
QMainWindow, QWidget#Root, QWidget#Page {{ background: {t.bg}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}

QFrame#Rail {{ background: {t.rail}; border: none; }}
QLabel#Brand {{ font-size: 17px; font-weight: 700; letter-spacing: 0.2px; }}
QLabel#BrandSub {{ color: {t.faint}; font-size: 12px; }}
QPushButton#Nav {{
    text-align: left; padding: 10px 14px; border: none; border-left: 3px solid transparent;
    border-radius: 0; background: transparent; color: {t.muted}; font-size: 14px;
}}
QPushButton#Nav:hover {{ color: {t.text}; background: {t.panel}; }}
QPushButton#Nav:checked {{ color: {t.text}; font-weight: 700; border-left: 3px solid {t.brass}; background: {t.panel}; }}
QPushButton#Nav:focus {{ outline: none; border-left: 3px solid {t.muted}; }}

QFrame#Hero {{ background: {t.panel}; border-radius: 20px; }}
QFrame#Panel {{ background: {t.panel}; border-radius: 12px; }}
QFrame#Banner {{ background: {t.panel}; border-left: 3px solid {t.brass}; border-radius: 6px; }}

QLabel#Display {{ font-size: 46px; font-weight: 300; }}
QLabel#Lede {{ font-size: 17px; color: {t.muted}; }}
QLabel#H1 {{ font-size: 28px; font-weight: 300; }}
QLabel#H2 {{ font-size: 16px; font-weight: 700; }}
QLabel#Muted {{ color: {t.muted}; }}
QLabel#Faint {{ color: {t.faint}; font-size: 12.5px; }}
QLabel#FigLabel {{ color: {t.muted}; }}
QLabel#FigValue {{ font-size: 16px; font-weight: 700; }}
QLabel#FigNote {{ color: {t.faint}; font-size: 13px; }}
QLabel#Good {{ color: {t.good}; font-size: 13px; }}
QLabel#Bad {{ color: {t.bad}; font-size: 13px; }}
QLabel#Insight {{ border-width: 0 0 0 3px; border-style: solid; border-color: {t.brass}; padding: 3px 0 3px 12px; font-size: 15px; }}
QLabel#BigFig {{ font-size: 30px; font-weight: 300; }}

QPushButton {{
    background: {t.panel2}; border: 1px solid transparent; border-radius: 8px; padding: 7px 14px;
}}
QPushButton:hover {{ border-color: {t.line}; background: {t.line}; }}
QPushButton:focus {{ border-color: {t.brass}; }}
QPushButton:disabled {{ color: {t.faint}; background: transparent; }}
QPushButton#Primary {{ background: {t.brass}; color: {t.on_brass}; font-weight: 700; }}
QPushButton#Primary:hover {{ background: {t.brass}; border-color: {t.text}; }}
QPushButton#Danger {{ color: {t.bad}; background: transparent; border: 1px solid {t.line}; }}
QPushButton#Danger:hover {{ border-color: {t.bad}; }}
QPushButton#Seg {{ border-radius: 8px; padding: 6px 13px; background: transparent; color: {t.muted}; }}
QPushButton#Seg:checked {{ background: {t.panel}; color: {t.text}; font-weight: 700; }}
QPushButton#Icon {{ padding: 4px 11px; font-size: 17px; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QPlainTextEdit {{
    background: {t.panel2}; border: 1px solid transparent; border-radius: 8px; padding: 6px 9px;
    selection-background-color: {t.brass}; selection-color: {t.on_brass};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus, QPlainTextEdit:focus {{ border-color: {t.brass}; }}
QComboBox QAbstractItemView {{ background: {t.panel}; border: 1px solid {t.line}; selection-background-color: {t.panel2}; selection-color: {t.text}; }}
QCheckBox {{ spacing: 9px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {t.faint}; background: transparent; }}
QCheckBox::indicator:checked {{ background: {t.brass}; border-color: {t.brass}; }}
QCheckBox:focus {{ color: {t.brass}; }}

QTableView, QTableWidget, QListWidget {{
    background: {t.panel}; border: none; border-radius: 12px;
    gridline-color: {t.line}; alternate-background-color: {t.bg};
    selection-background-color: {t.panel2}; selection-color: {t.text};
}}
QTableView::item {{ padding: 4px 6px; }}
QHeaderView::section {{
    background: {t.panel}; color: {t.faint}; border: none; border-bottom: 1px solid {t.line};
    padding: 8px 6px; font-weight: 700; font-size: 13px;
}}
QTableCornerButton::section {{ background: {t.panel}; border: none; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {t.muted}; padding: 9px 16px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {t.text}; border-bottom: 2px solid {t.brass}; font-weight: 700; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 3px; }}
QScrollBar::handle:vertical {{ background: {t.line}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t.faint}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 3px; }}
QScrollBar::handle:horizontal {{ background: {t.line}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {t.panel2}; color: {t.text}; border: 1px solid {t.line}; padding: 7px; border-radius: 6px; }}
QProgressBar {{ background: {t.panel2}; border: none; border-radius: 4px; max-height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {t.brass}; border-radius: 4px; }}
QMenu {{ background: {t.panel}; border: 1px solid {t.line}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t.panel2}; }}
QCalendarWidget QWidget {{ alternate-background-color: {t.panel2}; }}
"""
