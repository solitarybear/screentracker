"""Assign apps to categories, edit categories and matching rules."""

from __future__ import annotations

import copy
import re

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QColorDialog,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QWidget,
)

from screentracker.common.timeutil import format_duration
from screentracker.config.defaults import CATEGORY_TYPES, DEFAULT_RULES, UNCATEGORIZED

from ..widgets import Card
from .base import Page


def exact_app_pattern(app: str) -> str:
    return "re:^" + re.escape(app) + "$"


def _table(cols: list[str]) -> QTableWidget:
    t = QTableWidget(0, len(cols))
    t.setHorizontalHeaderLabels(cols)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(46)  # room for the drop-downs and buttons in the cells
    t.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setShowGrid(False)
    t.setAlternatingRowColors(True)
    t.setMinimumHeight(460)
    return t


class CategoriesPage(Page):
    title = "Categories"
    refresh_on_settings = False

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        info = QLabel("Categories decide what counts as productive, neutral or distracting. "
                      "Changes apply to all past data instantly. Browser windows are refined by their title "
                      "(e.g. YouTube → Entertainment, GitHub → Development).")
        info.setObjectName("Muted")
        info.setWordWrap(True)
        self.body.addWidget(info)
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs, 1)
        self.tabs.addTab(self._build_apps(), "Apps")
        self.tabs.addTab(self._build_categories(), "Categories")
        self.tabs.addTab(self._build_rules(), "Rules")
        self._loading = False

    # ------------------------------------------------------------- apps tab
    def _build_apps(self) -> QWidget:
        card = Card()
        tools = QHBoxLayout()
        self.app_filter = QLineEdit()
        self.app_filter.setPlaceholderText("Filter apps…")
        self.app_filter.textChanged.connect(self._filter_apps)
        self.only_uncat = QPushButton("Show uncategorised only")
        self.only_uncat.setCheckable(True)
        self.only_uncat.toggled.connect(self._filter_apps)
        tools.addWidget(self.app_filter, 1)
        tools.addWidget(self.only_uncat)
        card.lay.addLayout(tools)
        self.apps_table = _table(["App", "Tracked time", "Category"])
        hh = self.apps_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.apps_table.setColumnWidth(2, 190)
        card.add(self.apps_table, 1)
        return card

    def _fill_apps(self):
        an = self.ctx.analytics
        apps = self.ctx.db.known_apps()
        names = self.ctx.category_names()
        self.apps_table.setRowCount(len(apps))
        for i, (app, app_id, secs) in enumerate(apps):
            item = QTableWidgetItem(app)
            item.setToolTip(app_id)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.apps_table.setItem(i, 0, item)
            t = QTableWidgetItem(format_duration(secs))
            t.setFlags(t.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.apps_table.setItem(i, 1, t)
            combo = QComboBox()
            combo.addItems(names)
            combo.setCurrentText(an.cat.app_category(app, app_id))
            combo.currentTextChanged.connect(lambda cat, a=app: self._assign_app(a, cat))
            self.apps_table.setCellWidget(i, 2, combo)
        self._filter_apps()

    def _filter_apps(self, *_):
        needle = self.app_filter.text().strip().lower()
        only = self.only_uncat.isChecked()
        for i in range(self.apps_table.rowCount()):
            name = self.apps_table.item(i, 0).text().lower()
            combo = self.apps_table.cellWidget(i, 2)
            hide = (needle and needle not in name) or (only and combo.currentText() != UNCATEGORIZED)
            self.apps_table.setRowHidden(i, bool(hide))

    def _assign_app(self, app: str, category: str):
        if self._loading:
            return
        pattern = exact_app_pattern(app)
        rules = [r for r in self.ctx.settings["category_rules"]
                 if not (r["field"] == "app" and r["pattern"] == pattern)]
        rules.insert(0, {"field": "app", "pattern": pattern, "category": category})
        self.ctx.save_settings(category_rules=rules)
        self._fill_rules()

    # ------------------------------------------------------- categories tab
    def _build_categories(self) -> QWidget:
        card = Card()
        tools = QHBoxLayout()
        add = QPushButton("+ Add category")
        add.setObjectName("Suggested")
        add.clicked.connect(self._add_category)
        tools.addWidget(QLabel("Click a colour to change it."))
        tools.addStretch()
        tools.addWidget(add)
        card.lay.addLayout(tools)
        self.cat_table = _table(["Category", "Type", "Colour", ""])
        hh = self.cat_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c, w in ((1, 160), (2, 110), (3, 90)):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
            self.cat_table.setColumnWidth(c, w)
        card.add(self.cat_table, 1)
        return card

    def _fill_categories(self):
        cats = self.ctx.settings["categories"]
        self.cat_table.setRowCount(len(cats))
        for i, (name, meta) in enumerate(cats.items()):
            item = QTableWidgetItem(name)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.cat_table.setItem(i, 0, item)
            kind = QComboBox()
            kind.addItems(CATEGORY_TYPES)
            kind.setCurrentText(meta.get("type", "neutral"))
            kind.currentTextChanged.connect(lambda v, n=name: self._set_cat(n, type=v))
            self.cat_table.setCellWidget(i, 1, kind)
            hex_ = meta.get("color", "#999999")
            col = QPushButton(hex_)
            ink = "#1E1E1E" if QColor(hex_).lightnessF() > 0.6 else "#FFFFFF"
            col.setStyleSheet(f"background:{hex_}; color:{ink}; border:none; font-weight:600;")
            col.setAccessibleName(f"Colour for {name}")
            col.clicked.connect(lambda _=False, n=name: self._pick_color(n))
            self.cat_table.setCellWidget(i, 2, col)
            if name != UNCATEGORIZED:
                rm = QPushButton("Delete")
                rm.setObjectName("Destructive")
                rm.clicked.connect(lambda _=False, n=name: self._delete_category(n))
                self.cat_table.setCellWidget(i, 3, rm)
            else:
                self.cat_table.setCellWidget(i, 3, QLabel(""))

    def _set_cat(self, name: str, **meta):
        cats = copy.deepcopy(self.ctx.settings["categories"])
        cats.setdefault(name, {}).update(meta)
        self.ctx.save_settings(categories=cats)

    def _pick_color(self, name: str):
        cur = QColor(self.ctx.settings["categories"][name].get("color", "#999999"))
        c = QColorDialog.getColor(cur, self, f"Colour for {name}")
        if c.isValid():
            self._set_cat(name, color=c.name())
            self._fill_categories()

    def _add_category(self):
        name, ok = QInputDialog.getText(self, "New category", "Name:")
        name = name.strip()
        if not ok or not name:
            return
        if name in self.ctx.settings["categories"]:
            QMessageBox.information(self, "New category", f"'{name}' already exists.")
            return
        self._set_cat(name, type="neutral", color="#7FC8F8")
        self.refresh()

    def _delete_category(self, name: str):
        if QMessageBox.question(self, "Delete category",
                                f"Delete '{name}'? Rules pointing to it will be removed and its apps become "
                                f"Uncategorized.") != QMessageBox.StandardButton.Yes:
            return
        cats = copy.deepcopy(self.ctx.settings["categories"])
        cats.pop(name, None)
        rules = [r for r in self.ctx.settings["category_rules"] if r["category"] != name]
        limits = {k: v for k, v in self.ctx.settings["daily_limits"].items() if k != name}
        self.ctx.save_settings(categories=cats, category_rules=rules, daily_limits=limits)
        self.refresh()

    # ------------------------------------------------------------ rules tab
    def _build_rules(self) -> QWidget:
        card = Card()
        hint = QLabel("Rules are checked top to bottom. Pattern = case-insensitive text contained in the app name "
                      "or id (field 'app') or in a browser window title (field 'title'). Prefix with re: for a "
                      "regular expression.")
        hint.setObjectName("Faint")
        hint.setWordWrap(True)
        card.add(hint)
        tools = QHBoxLayout()
        for text, fn in (("+ Add", self._add_rule), ("Remove", self._remove_rule), ("↑", lambda: self._move_rule(-1)),
                         ("↓", lambda: self._move_rule(1)), ("Reset to defaults", self._reset_rules)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            tools.addWidget(b)
        tools.addStretch()
        self.save_rules_btn = QPushButton("Save rules")
        self.save_rules_btn.setObjectName("Suggested")
        self.save_rules_btn.clicked.connect(self._save_rules)
        tools.addWidget(self.save_rules_btn)
        card.lay.addLayout(tools)
        self.rules_table = _table(["Field", "Pattern", "Category"])
        hh = self.rules_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.rules_table.setColumnWidth(0, 100)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.rules_table.setColumnWidth(2, 190)
        card.add(self.rules_table, 1)
        return card

    def _rule_row(self, i: int, rule: dict):
        field = QComboBox()
        field.addItems(["app", "title"])
        field.setCurrentText(rule["field"])
        self.rules_table.setCellWidget(i, 0, field)
        self.rules_table.setItem(i, 1, QTableWidgetItem(rule["pattern"]))
        cat = QComboBox()
        cat.addItems(self.ctx.category_names())
        cat.setCurrentText(rule["category"])
        self.rules_table.setCellWidget(i, 2, cat)

    def _fill_rules(self):
        rules = self.ctx.settings["category_rules"]
        self.rules_table.setRowCount(len(rules))
        for i, r in enumerate(rules):
            self._rule_row(i, r)

    def _collect_rules(self) -> list[dict]:
        out = []
        for i in range(self.rules_table.rowCount()):
            pat = (self.rules_table.item(i, 1).text() if self.rules_table.item(i, 1) else "").strip()
            if not pat:
                continue
            out.append({"field": self.rules_table.cellWidget(i, 0).currentText(), "pattern": pat,
                        "category": self.rules_table.cellWidget(i, 2).currentText()})
        return out

    def _add_rule(self):
        rules = self._collect_rules()
        rules.insert(0, {"field": "app", "pattern": "", "category": UNCATEGORIZED})
        self.rules_table.setRowCount(len(rules))
        for i, r in enumerate(rules):
            self._rule_row(i, r)
        self.rules_table.setCurrentCell(0, 1)
        self.rules_table.editItem(self.rules_table.item(0, 1))

    def _remove_rule(self):
        rows = sorted({i.row() for i in self.rules_table.selectedIndexes()}, reverse=True)
        for r in rows:
            self.rules_table.removeRow(r)

    def _move_rule(self, delta: int):
        rules = self._collect_rules()
        if len(rules) != self.rules_table.rowCount():  # rows without a pattern would shift the indexes
            QMessageBox.information(self, "Move rule", "Give every rule a pattern, or remove the empty ones, first.")
            return
        row = self.rules_table.currentRow()
        new = row + delta
        if row < 0 or not (0 <= new < len(rules)):
            return
        rules[row], rules[new] = rules[new], rules[row]
        for i, r in enumerate(rules):
            self._rule_row(i, r)
        self.rules_table.selectRow(new)

    def _save_rules(self):
        bad = []
        for r in self._collect_rules():
            if r["pattern"].startswith("re:"):
                try:
                    re.compile(r["pattern"][3:])
                except re.error as exc:
                    bad.append(f"{r['pattern']}: {exc}")
        if bad:
            QMessageBox.warning(self, "Invalid rule", "Fix these regular expressions:\n" + "\n".join(bad))
            return
        self.ctx.save_settings(category_rules=self._collect_rules())
        self._fill_apps()

    def _reset_rules(self):
        if QMessageBox.question(self, "Reset rules", "Replace all rules (including your app assignments) with the "
                                "defaults?") != QMessageBox.StandardButton.Yes:
            return
        self.ctx.save_settings(category_rules=copy.deepcopy(DEFAULT_RULES))
        self.refresh()

    # -------------------------------------------------------------- refresh
    def refresh(self):
        self._loading = True
        try:
            self._fill_apps()
            self._fill_categories()
            self._fill_rules()
        finally:
            self._loading = False
