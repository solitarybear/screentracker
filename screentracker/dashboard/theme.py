"""Design tokens and Qt style sheet, modelled on Ubuntu Settings (GNOME / Yaru).

The default theme follows the desktop: dark or light from the GNOME colour scheme (Windows: the
app mode in Personalisation), and the accent the user picked.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
from dataclasses import dataclass, replace

FONT_STACK = "'Ubuntu Sans', 'Ubuntu', 'Cantarell', 'Noto Sans', 'Segoe UI', sans-serif"

# Yaru accent colours (Ubuntu 23.10+ "Appearance > Colour")
YARU_ACCENTS = {
    "": "#E95420", "bark": "#787859", "sage": "#657B69", "olive": "#4B8501", "viridian": "#03875B",
    "prussiangreen": "#308280", "blue": "#0073E5", "purple": "#7764D8", "magenta": "#B34CB3",
    "red": "#DA3450",
}


@dataclass(frozen=True)
class Theme:
    name: str
    window: str    # content background
    sidebar: str
    card: str      # boxed lists
    hover: str     # row hover / selected sidebar row
    line: str      # separators
    text: str
    muted: str     # subtitles (kept AA-readable)
    faint: str     # axis labels
    accent: str
    on_accent: str
    good: str
    bad: str
    warn: str
    idle: str

    # aliases used by the chart widgets
    @property
    def panel(self) -> str:
        return self.card

    @property
    def panel2(self) -> str:
        return self.hover

    @property
    def brass(self) -> str:
        return self.accent


DARK = Theme(
    name="dark", window="#242424", sidebar="#303030", card="#363636", hover="#424242", line="#474747",
    text="#FFFFFF", muted="#C0C0C0", faint="#9A9A9A", accent="#E95420", on_accent="#FFFFFF",
    good="#57E389", bad="#FF7B63", warn="#F8E45C", idle="#555555",
)

LIGHT = Theme(
    name="light", window="#FAFAFA", sidebar="#EBEBED", card="#FFFFFF", hover="#E8E8E8", line="#E2E2E2",
    text="#2E2E2E", muted="#5E5E5E", faint="#7A7A7A", accent="#E95420", on_accent="#FFFFFF",
    good="#1B8553", bad="#C01C28", warn="#9C6E03", idle="#D0D0D0",
)

_current = DARK


def _gsetting(key: str) -> str:
    return _gsetting_ns("org.gnome.desktop.interface", key)


def _gsetting_ns(schema: str, key: str) -> str:
    try:
        out = subprocess.run(["gsettings", "get", schema, key],
                             capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return out.strip().strip("'")


def abgr_to_hex(value: int) -> str:
    """Windows stores the accent as 0xAABBGGRR."""
    return f"#{value & 0xFF:02X}{(value >> 8) & 0xFF:02X}{(value >> 16) & 0xFF:02X}"


def _windows_theme() -> Theme:
    import winreg

    def read(path: str, name: str):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return winreg.QueryValueEx(key, name)[0]
        except OSError:
            return None

    light = read(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme")
    accent = read(r"Software\Microsoft\Windows\DWM", "AccentColor")
    base = DARK if light == 0 else LIGHT
    return replace(base, accent=abgr_to_hex(accent) if isinstance(accent, int) else "#0078D4")


def system_theme() -> Theme:
    """Dark/light and accent as set in Ubuntu Settings > Appearance (or Windows Personalisation)."""
    if sys.platform == "win32":
        return _windows_theme()
    gtk = _gsetting("gtk-theme")  # e.g. Yaru-bark-dark
    dark = _gsetting("color-scheme") == "prefer-dark" or gtk.endswith("-dark")
    variant = gtk.removeprefix("Yaru").removesuffix("-dark").strip("-") if gtk.startswith("Yaru") else ""
    base = DARK if dark else LIGHT
    return replace(base, accent=YARU_ACCENTS.get(variant, YARU_ACCENTS[""]))


def current() -> Theme:
    return _current


def set_theme(name: str) -> Theme:
    """``system`` follows Ubuntu; ``dark``/``light`` force the scheme but keep the Ubuntu accent."""
    global _current
    sys_t = system_theme()
    if name in ("dark", "light"):
        _current = replace(DARK if name == "dark" else LIGHT, accent=sys_t.accent)
    else:
        _current = sys_t
    return _current


def _arrow(direction: str, color: str) -> str:
    """Path of a small chevron SVG in ``color`` (Qt style sheets can only draw arrows from files)."""
    pts = {"down": "4,6 8,10 12,6", "up": "4,10 8,6 12,10", "left": "10,4 6,8 10,12",
           "right": "6,4 10,8 6,12"}[direction]
    f = Path(tempfile.gettempdir()) / f"screentracker-{direction}-{color.lstrip('#')}.svg"
    if not f.exists():
        f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"><polyline points="{pts}" '
                     f'fill="none" stroke="{color}" stroke-width="1.6" stroke-linecap="round" '
                     f'stroke-linejoin="round"/></svg>')
    return f.as_posix()


def stylesheet(t: Theme) -> str:
    down, up = _arrow("down", t.muted), _arrow("up", t.muted)
    left, right = _arrow("left", t.text), _arrow("right", t.text)
    return f"""
* {{ font-family: {FONT_STACK}; font-size: 14px; color: {t.text}; }}
QMainWindow, QWidget#Root, QWidget#Page, QWidget#Clamp {{ background: {t.window}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}

QFrame#Sidebar {{ background: {t.sidebar}; border: none; border-right: 1px solid {t.line}; }}
QLabel#SidebarTitle {{ font-weight: 700; font-size: 15px; }}
QPushButton#Nav {{
    text-align: left; padding: 9px 12px; border: none; border-radius: 8px;
    background: transparent; font-size: 14px;
}}
QPushButton#Nav:hover {{ background: {t.hover}; }}
QPushButton#Nav:checked {{ background: {t.hover}; font-weight: 700; }}
QPushButton#Nav:focus {{ outline: none; }}

QFrame#HeaderBar {{ background: {t.window}; border: none; }}
QFrame#SidebarHeader {{ background: transparent; border: none; }}
QLabel#HeaderTitle {{ font-weight: 700; font-size: 15px; }}

QFrame#BoxedList {{ background: {t.card}; border: 1px solid {t.line}; border-radius: 12px; }}
QFrame#Separator {{ background: {t.line}; border: none; max-height: 1px; min-height: 1px; }}
QWidget#Row {{ background: transparent; }}
QLabel#RowTitle {{ font-size: 15px; }}
QLabel#RowSubtitle {{ color: {t.muted}; font-size: 13px; }}
QLabel#RowValue {{ color: {t.muted}; font-size: 14px; }}
QLabel#RowValueStrong {{ font-size: 15px; font-weight: 700; }}
QLabel#GroupTitle {{ font-weight: 700; font-size: 15px; }}
QLabel#GroupDesc {{ color: {t.muted}; font-size: 13px; }}
QLabel#Big {{ font-size: 34px; font-weight: 300; }}
QLabel#BigCaption {{ color: {t.muted}; font-size: 13px; }}
QLabel#Good {{ color: {t.good}; }}
QLabel#Bad {{ color: {t.bad}; }}
QLabel#Warn {{ color: {t.warn}; }}
QLabel#Muted {{ color: {t.muted}; }}
QLabel#Faint {{ color: {t.faint}; font-size: 13px; }}

QPushButton {{
    background: {t.hover}; border: none; border-radius: 8px; padding: 7px 14px; font-weight: 600;
}}
QPushButton:hover {{ background: {t.line}; }}
QPushButton:focus {{ outline: none; border: 2px solid {t.accent}; padding: 5px 12px; }}
QPushButton:disabled {{ color: {t.faint}; }}
QPushButton#Suggested {{ background: {t.accent}; color: {t.on_accent}; }}
QPushButton#Suggested:hover {{ background: {t.accent}; }}
QPushButton#Destructive {{ color: {t.bad}; }}
QPushButton#Flat {{ background: transparent; }}
QPushButton#Flat:hover {{ background: {t.hover}; }}
QPushButton#WinButton {{ background: {t.hover}; border-radius: 13px; padding: 0; border: none; }}
QPushButton#WinButton:hover {{ background: {t.line}; }}
QPushButton#Seg {{ border-radius: 8px; padding: 6px 12px; background: transparent; }}
QPushButton#Seg:checked {{ background: {t.hover}; font-weight: 700; }}

QLineEdit, QSpinBox, QComboBox, QDateEdit, QPlainTextEdit {{
    background: {t.hover}; border: 2px solid transparent; border-radius: 8px; padding: 4px 8px;
    selection-background-color: {t.accent}; selection-color: {t.on_accent};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus, QPlainTextEdit:focus {{ border-color: {t.accent}; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ border: none; background: transparent; width: 18px; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {t.line}; }}
QAbstractSpinBox::up-arrow {{ image: url({up}); width: 12px; height: 12px; }}
QAbstractSpinBox::down-arrow {{ image: url({down}); width: 12px; height: 12px; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; background: transparent; width: 26px; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({down}); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {t.card}; border: 1px solid {t.line}; selection-background-color: {t.hover}; selection-color: {t.text}; }}
QCheckBox {{ spacing: 9px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 2px solid {t.faint}; background: transparent; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border-color: {t.accent}; }}

QTableView, QTableWidget {{
    background: {t.card}; border: none; gridline-color: {t.line};
    alternate-background-color: {t.card}; selection-background-color: {t.hover}; selection-color: {t.text};
}}
QTableView::item {{ padding: 6px 8px; border-bottom: 1px solid {t.line}; }}
QHeaderView::section {{
    background: {t.card}; color: {t.muted}; border: none; border-bottom: 1px solid {t.line};
    padding: 8px; font-weight: 700; font-size: 13px;
}}
QTableCornerButton::section {{ background: {t.card}; border: none; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; padding: 7px 16px; border-radius: 8px; margin-right: 4px; }}
QTabBar::tab:selected {{ background: {t.hover}; font-weight: 700; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 3px; }}
QScrollBar::handle:vertical {{ background: {t.line}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t.faint}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 3px; }}
QScrollBar::handle:horizontal {{ background: {t.line}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {t.card}; color: {t.text}; border: 1px solid {t.line}; padding: 7px; border-radius: 6px; }}
QProgressBar {{ background: {t.hover}; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; color: transparent; }}
QProgressBar::chunk {{ background: {t.accent}; border-radius: 4px; }}

QCalendarWidget {{ background: {t.card}; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{
    background: {t.card}; border-bottom: 1px solid {t.line}; padding: 6px 6px;
}}
QCalendarWidget QToolButton {{
    background: transparent; border: none; border-radius: 6px; padding: 5px 8px;
    font-weight: 700; font-size: 14px; color: {t.text};
}}
QCalendarWidget QToolButton:hover {{ background: {t.hover}; }}
QCalendarWidget QToolButton::menu-indicator {{ image: none; width: 0; }}
QCalendarWidget QToolButton#qt_calendar_prevmonth {{ qproperty-icon: url({left}); min-width: 28px; }}
QCalendarWidget QToolButton#qt_calendar_nextmonth {{ qproperty-icon: url({right}); min-width: 28px; }}
QCalendarWidget QSpinBox {{ min-width: 64px; font-weight: 700; padding: 2px 4px; }}
QCalendarWidget QTableView {{
    background: {t.card}; border: none; outline: 0; alternate-background-color: {t.card};
    selection-background-color: {t.accent}; selection-color: {t.on_accent};
}}
QCalendarWidget QTableView::item {{ padding: 0; border: none; border-radius: 6px; }}
QCalendarWidget QTableView::item:hover {{ background: {t.hover}; }}
QCalendarWidget QTableView::item:selected {{ background: {t.accent}; color: {t.on_accent}; }}
QCalendarWidget QTableView:disabled {{ color: {t.faint}; }}
QMenu {{ background: {t.card}; border: 1px solid {t.line}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t.hover}; }}
"""
