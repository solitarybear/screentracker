"""Export activity and reports to CSV, JSON, Excel, HTML and PDF."""

from __future__ import annotations

import csv
import html
import json
from datetime import date, datetime
from pathlib import Path

from screentracker.analytics.engine import Analytics
from screentracker.common.timeutil import format_duration, range_bounds
from screentracker.version import APP_NAME, __version__

FORMATS = ("csv", "json", "xlsx", "html", "pdf")


def _sessions(an: Analytics, first: date, last: date):
    start, end = range_bounds(first, last)
    for s in an.segments(start, end):
        yield {
            "start": datetime.fromtimestamp(s.start).isoformat(timespec="seconds"),
            "end": datetime.fromtimestamp(s.end).isoformat(timespec="seconds"),
            "duration_seconds": round(s.duration, 1),
            "state": s.state,
            "app": s.app,
            "app_id": s.app_id,
            "category": s.category,
            "title": s.title,
        }


def _report_data(an: Analytics, first: date, last: date) -> dict:
    s = an.summary(first, last)
    return {
        "generator": f"{APP_NAME} {__version__}",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "range": {"first_day": first.isoformat(), "last_day": last.isoformat()},
        "summary": {
            "active_seconds": round(s.active),
            "idle_seconds": round(s.idle),
            "screen_on_seconds": round(s.screen_on),
            "productive_seconds": round(s.productive),
            "neutral_seconds": round(s.neutral),
            "distracting_seconds": round(s.distracting),
            "productive_share_percent": round(s.productive_share, 1),
            "app_switches": s.switches,
            "sessions": s.sessions,
            "longest_focus_seconds": round(s.longest_focus),
            "longest_focus_category": s.longest_focus_category,
            "days_with_data": s.days_with_data,
            "daily_average_active_seconds": round(s.daily_average),
        },
        "apps": [
            {"app": a.app, "category": a.category, "active_seconds": round(a.seconds),
             "open_seconds": round(a.runtime), "share_percent": round(a.share, 1)}
            for a in an.by_app(first, last)
        ],
        "categories": [
            {"category": c.category, "type": c.kind, "active_seconds": round(c.seconds),
             "share_percent": round(c.share, 1)}
            for c in an.by_category(first, last)
        ],
        "days": [
            {"day": d.day.isoformat(), "active_seconds": round(d.active), "idle_seconds": round(d.idle),
             "productive_seconds": round(d.productive), "distracting_seconds": round(d.distracting)}
            for d in an.daily_totals(first, last)
        ],
    }


def export_csv(an, first, last, path: Path) -> None:
    fields = ["start", "end", "duration_seconds", "state", "app", "app_id", "category", "title"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in _sessions(an, first, last):
            w.writerow(row)


def export_json(an, first, last, path: Path) -> None:
    data = _report_data(an, first, last)
    data["sessions"] = list(_sessions(an, first, last))
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def export_xlsx(an, first, last, path: Path) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("Excel export needs openpyxl: pip install openpyxl") from exc
    data = _report_data(an, first, last)
    wb = Workbook()
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="3B5BDB")

    def sheet(ws, headers, rows):
        ws.append(headers)
        for c in ws[1]:
            c.font, c.fill = head_font, head_fill
        for r in rows:
            ws.append(r)
        for i, h in enumerate(headers, 1):
            width = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:500]] or [10])
            ws.column_dimensions[get_column_letter(i)].width = min(60, width + 2)
        ws.freeze_panes = "A2"

    hours = lambda secs: round(secs / 3600, 2)  # noqa: E731
    ws = wb.active
    ws.title = "Summary"
    summ = data["summary"]
    sheet(ws, ["Metric", "Value"], [
        ["Range", f"{first} to {last}"],
        ["Active time (h)", hours(summ["active_seconds"])],
        ["Idle time (h)", hours(summ["idle_seconds"])],
        ["Screen-on time (h)", hours(summ["screen_on_seconds"])],
        ["Productive (h)", hours(summ["productive_seconds"])],
        ["Distracting (h)", hours(summ["distracting_seconds"])],
        ["Productive share (%)", summ["productive_share_percent"]],
        ["Daily average active (h)", hours(summ["daily_average_active_seconds"])],
        ["App switches", summ["app_switches"]],
        ["Longest focus (min)", round(summ["longest_focus_seconds"] / 60)],
    ])
    sheet(wb.create_sheet("Apps"), ["App", "Category", "Active (h)", "Open (h)", "Share (%)"],
          [[a["app"], a["category"], hours(a["active_seconds"]), hours(a["open_seconds"]), a["share_percent"]]
           for a in data["apps"]])
    sheet(wb.create_sheet("Categories"), ["Category", "Type", "Active (h)", "Share (%)"],
          [[c["category"], c["type"], hours(c["active_seconds"]), c["share_percent"]] for c in data["categories"]])
    sheet(wb.create_sheet("Daily"), ["Day", "Active (h)", "Idle (h)", "Productive (h)", "Distracting (h)"],
          [[d["day"], hours(d["active_seconds"]), hours(d["idle_seconds"]), hours(d["productive_seconds"]),
            hours(d["distracting_seconds"])] for d in data["days"]])
    sess = list(_sessions(an, first, last))
    sheet(wb.create_sheet("Sessions"), ["Start", "End", "Seconds", "State", "App", "Category", "Title"],
          [[s["start"], s["end"], s["duration_seconds"], s["state"], s["app"], s["category"], s["title"]]
           for s in sess])
    wb.save(path)


def build_html(an: Analytics, first: date, last: date) -> str:
    data = _report_data(an, first, last)
    summ = data["summary"]
    esc = html.escape
    rng = first.strftime("%a %d %b %Y") if first == last else f"{first:%d %b %Y} – {last:%d %b %Y}"
    cards = [
        ("Active time", format_duration(summ["active_seconds"])),
        ("Screen on", format_duration(summ["screen_on_seconds"])),
        ("Productive", f'{summ["productive_share_percent"]:.0f}%'),
        ("Longest focus", format_duration(summ["longest_focus_seconds"])),
    ]
    if first != last:
        cards[1] = ("Daily average", format_duration(summ["daily_average_active_seconds"]))

    def bar(pct, color):
        return (f'<div style="background:#e9ecef;border-radius:4px;height:10px;width:100%">'
                f'<div style="background:{color};height:10px;border-radius:4px;width:{max(1, pct):.1f}%">'
                f'</div></div>')

    colors = {c.category: c.color for c in an.by_category(first, last)}
    rows_cat = "".join(
        f'<tr><td><span style="color:{colors.get(c["category"], "#999")}">■</span> {esc(c["category"])}</td>'
        f'<td>{format_duration(c["active_seconds"])}</td><td style="width:45%">{bar(c["share_percent"], colors.get(c["category"], "#999"))}</td>'
        f'<td align="right">{c["share_percent"]:.0f}%</td></tr>'
        for c in data["categories"]
    )
    rows_app = "".join(
        f'<tr><td>{esc(a["app"])}</td><td>{esc(a["category"])}</td><td>{format_duration(a["active_seconds"])}</td>'
        f'<td>{format_duration(a["open_seconds"])}</td><td align="right">{a["share_percent"]:.0f}%</td></tr>'
        for a in data["apps"][:25]
    )
    rows_day = ""
    if first != last:
        rows_day = "<h2>Daily breakdown</h2><table><tr><th>Day</th><th>Active</th><th>Productive</th><th>Distracting</th></tr>" + "".join(
            f'<tr><td>{d["day"]}</td><td>{format_duration(d["active_seconds"])}</td>'
            f'<td>{format_duration(d["productive_seconds"])}</td><td>{format_duration(d["distracting_seconds"])}</td></tr>'
            for d in data["days"]
        ) + "</table>"
    card_html = "".join(
        f'<td class="card"><div class="lbl">{esc(k)}</div><div class="val">{esc(v)}</div></td>' for k, v in cards
    )
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{APP_NAME} report – {esc(rng)}</title>
<style>
body {{ font-family: 'Inter','Ubuntu','Segoe UI',sans-serif; color:#1f2937; margin:32px; }}
h1 {{ font-size:22px; margin:0 0 4px 0; }}
h2 {{ font-size:15px; margin:24px 0 8px 0; color:#374151; }}
.sub {{ color:#6b7280; font-size:12px; }}
table {{ border-collapse:collapse; width:100%; font-size:12px; }}
th {{ text-align:left; color:#6b7280; font-weight:600; border-bottom:1px solid #e5e7eb; padding:6px 4px; }}
td {{ padding:5px 4px; border-bottom:1px solid #f3f4f6; }}
td.card {{ border:1px solid #e5e7eb; padding:10px 14px; width:25%; }}
.lbl {{ color:#6b7280; font-size:11px; }} .val {{ font-size:20px; font-weight:700; }}
</style></head><body>
<h1>Screen time report</h1>
<div class="sub">{esc(rng)} · generated {datetime.now():%d %b %Y %H:%M} by {APP_NAME} {__version__} · {summ["app_switches"]} app switches · idle {format_duration(summ["idle_seconds"])}</div>
<h2>Overview</h2><table><tr>{card_html}</tr></table>
<h2>Categories</h2><table><tr><th>Category</th><th>Time</th><th></th><th></th></tr>{rows_cat}</table>
<h2>Top applications</h2><table><tr><th>App</th><th>Category</th><th>Active</th><th>Open</th><th align="right">Share</th></tr>{rows_app}</table>
{rows_day}
</body></html>"""


def export_html(an, first, last, path: Path) -> None:
    path.write_text(build_html(an, first, last), encoding="utf-8")


def export_pdf(an, first, last, path: Path) -> None:
    from PyQt6.QtCore import QMarginsF
    from PyQt6.QtGui import QGuiApplication, QPageLayout, QPageSize, QPdfWriter, QTextDocument

    app = None
    if QGuiApplication.instance() is None:
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QGuiApplication([])  # noqa: F841 - must outlive the document
    writer = QPdfWriter(str(path))
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                     QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter))
    writer.setTitle(f"{APP_NAME} report")
    doc = QTextDocument()
    doc.setHtml(build_html(an, first, last))
    doc.print(writer)


_EXPORTERS = {"csv": export_csv, "json": export_json, "xlsx": export_xlsx,
              "html": export_html, "pdf": export_pdf}


def export_report(an: Analytics, first: date, last: date, fmt: str, path: Path | str) -> Path:
    fmt = fmt.lower().lstrip(".")
    if fmt not in _EXPORTERS:
        raise ValueError(f"Unknown format {fmt!r}; choose from {', '.join(FORMATS)}")
    path = Path(path)
    if path.suffix.lower() != f".{fmt}":
        path = path.with_suffix(f".{fmt}")
    path.parent.mkdir(parents=True, exist_ok=True)
    _EXPORTERS[fmt](an, first, last, path)
    return path


def default_export_name(first: date, last: date, fmt: str) -> str:
    rng = first.isoformat() if first == last else f"{first.isoformat()}_to_{last.isoformat()}"
    return f"screentracker_{rng}.{fmt}"
