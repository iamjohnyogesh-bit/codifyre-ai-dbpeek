"""Render a database inspection as text, JSON or a single-file HTML dashboard."""

from __future__ import annotations

import datetime as dt
import html
import json
from typing import Any, List, Optional, Sequence

from . import __version__
from .inspect import DbInfo, TableInfo

MAX_CELL = 40


def human_bytes(value: float) -> str:
    units = ("B", "KB", "MB", "GB", "TB")
    size = float(value)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"  # pragma: no cover


def _cell(value: Any) -> str:
    if value is None:
        return "NULL"
    text = str(value)
    if len(text) > MAX_CELL:
        return text[: MAX_CELL - 1] + "\u2026"
    return text


def render_text(info: DbInfo, sample_limit: int = 5) -> str:
    lines: List[str] = [f"Codifyre AI dbpeek {__version__}"]
    lines.append(f"File:    {info.path} ({human_bytes(info.size_bytes)})")
    lines.append(
        f"SQLite:  {info.sqlite_version}, {info.page_size} byte pages, {info.page_count} pages"
    )
    lines.append(
        f"Objects: {info.table_count} table(s), {info.view_count} view(s), {info.total_rows} rows"
    )
    lines.append(f"Health:  integrity {info.integrity}, {info.foreign_key_violations} foreign key violation(s)")
    lines.append("")

    for table in info.tables:
        rows = "?" if table.rows is None else f"{table.rows}"
        lines.append(f"{table.name}  [{table.kind}, {rows} rows, {table.column_count} columns]")
        for column in table.columns:
            flags = []
            if column.primary_key:
                flags.append("pk")
            if column.not_null:
                flags.append("not null")
            if column.default is not None:
                flags.append(f"default {column.default}")
            suffix = f"  ({', '.join(flags)})" if flags else ""
            lines.append(f"  {column.name}  {column.type or '-'}{suffix}")
        if table.indexes:
            for index in table.indexes:
                kind = "unique index" if index.unique else "index"
                lines.append(f"  {kind} {index.name} on ({', '.join(index.columns)})")
        if table.foreign_keys:
            for key in table.foreign_keys:
                lines.append(f"  references {key.table}({key.to_column}) from {key.from_column}")
        if sample_limit > 0 and table.sample:
            header = list(table.sample[0].keys())
            lines.append("  sample: " + " | ".join(header))
            for row in table.sample:
                lines.append("          " + " | ".join(_cell(row.get(name)) for name in header))
        elif sample_limit > 0 and table.rows == 0:
            lines.append("  sample: (empty table)")
        lines.append("")

    if info.errors:
        lines.append("Warnings")
        for message in info.errors:
            lines.append(f"  - {message}")
    return "\n".join(lines).rstrip()


def render_json(info: DbInfo) -> str:
    return json.dumps(info.to_dict(), indent=2, ensure_ascii=False, default=str)


_CSS = """
:root{--bg:#0d1117;--panel:#161b22;--panel2:#1c2129;--border:#30363d;--text:#e6edf3;--muted:#8b949e;
--accent:#2f81f7;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--shadow:0 1px 0 rgba(255,255,255,0.03);}
body.light{--bg:#f6f8fa;--panel:#fff;--panel2:#f0f3f6;--border:#d0d7de;--text:#1f2328;--muted:#59636e;
--accent:#0969da;--ok:#1a7f37;--warn:#9a6700;--bad:#cf222e;--shadow:0 1px 3px rgba(31,35,40,0.06);}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;font-size:15px;line-height:1.5}
.wrap{max-width:1100px;margin:0 auto;padding:0 20px 56px}
.topbar{display:flex;align-items:center;gap:14px;padding:18px 0 16px;border-bottom:1px solid var(--border);margin-bottom:24px}
.brand{display:flex;align-items:center;gap:10px}
.logo{width:32px;height:32px;border-radius:8px;background:linear-gradient(135deg,#2f81f7,#8250df);color:#fff;font-weight:700;display:flex;align-items:center;justify-content:center}
.brand-name{font-weight:650}.brand-sub{color:var(--muted);font-size:13px}
.spacer{flex:1}
.toggle{border:1px solid var(--border);background:var(--panel);color:var(--text);border-radius:8px;padding:7px 12px;font-size:13px;cursor:pointer;font-family:inherit}
.toggle:hover{border-color:var(--accent);color:var(--accent)}
h1{font-size:22px;margin:0 0 4px;font-weight:650}
.sub{color:var(--muted);font-size:13px;margin:0 0 20px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:26px}
.card{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:14px 16px;box-shadow:var(--shadow)}
.card .k{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:0.06em}
.card .v{font-size:23px;font-weight:650;margin-top:4px}
.card .n{color:var(--muted);font-size:12px}
section{margin-bottom:26px}
section>h2{font-size:16px;margin:0 0 12px;font-weight:650}
.panel{background:var(--panel);border:1px solid var(--border);border-radius:10px;overflow:hidden;box-shadow:var(--shadow);margin-bottom:14px}
.panel h3{margin:0;padding:12px 14px;font-size:14.5px;background:var(--panel2);border-bottom:1px solid var(--border);display:flex;gap:10px;align-items:center}
.panel h3 .muted{color:var(--muted);font-weight:400;font-size:12.5px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:7px 12px;border-bottom:1px solid var(--border);white-space:nowrap}
th{background:transparent;color:var(--muted);font-size:11.5px;text-transform:uppercase;letter-spacing:0.05em}
tbody tr:last-child td{border-bottom:none}
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12.5px}
.tag{display:inline-block;padding:1px 7px;border-radius:999px;font-size:11px;font-weight:600;text-transform:uppercase;background:rgba(47,129,247,0.14);color:var(--accent)}
.tag.pk{background:rgba(63,185,80,0.16);color:var(--ok)}
.null{color:var(--muted);font-style:italic}
.scroll{overflow-x:auto}
footer{color:var(--muted);font-size:12.5px;border-top:1px solid var(--border);padding-top:16px}

/* ---- Codifyre AI · Rieelo theme -------------------------------------------
   Design tokens lifted from rieelo.webflow.io: warm canvas, flat surfaces,
   tight display type, pill controls, brand yellow #fece00 and pink #f0466e.
   Appended after each dashboard's own CSS so it wins on equal specificity.
   Dark stays the default; body.light carries the site's light palette.
   -------------------------------------------------------------------------- */
:root{
  --bg:#0e0e0e; --panel:#171717; --panel-2:#1f1f1f; --panel2:#1f1f1f;
  --surface:#171717; --canvas:#0e0e0e;
  --border:#2a2a2a; --border-subtle:#232323;
  --text:#f6f6f4; --muted:#a3a3a3;
  --accent:#fece00; --accent-ink:#0e0e0e; --accent-soft:rgba(254,206,0,.14);
  --brand:#fece00; --brand-pink:#f0466e;
  --ok:#34d399; --warn:#fece00; --bad:#f0466e;
  --high:#f0466e; --medium:#fece00; --low:#a3a3a3;
  --radius-card:16px; --radius-pill:999px; --radius-sm:10px;
  --shadow:none;
  --font-sans:"Geist","Inter",ui-sans-serif,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  --font-mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
}
body.light{
  --bg:#f6f6f4; --panel:#ffffff; --panel-2:#f0f0ee; --panel2:#f0f0ee;
  --surface:#ffffff; --canvas:#f6f6f4;
  --border:#e4e4e2; --border-subtle:#ececea;
  --text:#0e0e0e; --muted:#6b6b6b;
  --accent:#fece00; --accent-ink:#0e0e0e; --accent-soft:rgba(254,206,0,.22);
  --brand:#fece00; --brand-pink:#f0466e;
  --ok:#0f9d63; --warn:#b58a00; --bad:#d92d55;
  --high:#d92d55; --medium:#b58a00; --low:#6b6b6b;
  --shadow:none;
}
html,body{background:var(--bg);}
body{
  font-family:var(--font-sans); font-size:15px; line-height:1.5; letter-spacing:-.01em;
  color:var(--text); -webkit-font-smoothing:antialiased;
}
h1,h2,h3,h4,.brand-name{font-family:var(--font-sans);}
h1{font-size:clamp(1.75rem,3.4vw,2.6rem); font-weight:600; letter-spacing:-.035em; line-height:1.06; margin:0 0 6px;}
section>h2,section h2{font-size:1.0625rem; font-weight:600; letter-spacing:-.015em; text-transform:none; color:var(--text); margin:0 0 12px;}
h3{font-size:1rem; font-weight:600; letter-spacing:-.01em;}
p,li,td,th,label,span{letter-spacing:inherit;}
.sub,.brand-sub,.card .n,.card .k,.muted,.note{color:var(--muted);}
.brand-name{font-weight:600; letter-spacing:-.02em;}
.logo{border-radius:10px; background:var(--brand); color:#0e0e0e; font-weight:700;}
.topbar{border-bottom:1px solid var(--border-subtle);}
a{color:inherit; text-decoration:underline; text-underline-offset:3px; text-decoration-thickness:1px; text-decoration-color:var(--border);}
a:hover{text-decoration-color:var(--accent); text-decoration-thickness:2px;}
.card,.panel,.group,.issue,.day,.stat{
  background:var(--panel); border:1px solid var(--border); border-radius:var(--radius-card); box-shadow:none;
}
.card{padding:18px 20px;}
.card .k{font-size:11px; font-weight:600; text-transform:uppercase; letter-spacing:.08em;}
.card .v{font-size:1.75rem; font-weight:600; letter-spacing:-.03em; font-variant-numeric:tabular-nums; margin-top:6px;}
.card .n{font-size:12.5px; margin-top:2px;}
.grid{gap:14px;}
.toggle,.btn,button.toggle{
  border:1px solid var(--border); background:var(--panel); color:var(--text);
  border-radius:var(--radius-pill); padding:9px 18px; font-size:13px; font-weight:500;
  font-family:inherit; cursor:pointer;
  transition:background-color .15s ease,border-color .15s ease,color .15s ease,transform .15s ease;
}
.toggle:hover,.btn:hover{background:var(--accent); border-color:var(--accent); color:var(--accent-ink);}
.toggle:active{transform:translateY(1px);}
:focus-visible{outline:2px solid var(--accent); outline-offset:2px; border-radius:6px;}
table{border-collapse:collapse;}
th{
  background:transparent; color:var(--muted); font-size:11px; font-weight:600;
  text-transform:uppercase; letter-spacing:.08em; border-bottom:1px solid var(--border);
  padding:10px 12px;
}
td{border-bottom:1px solid var(--border-subtle); padding:11px 12px;}
tbody tr:last-child td{border-bottom:none;}
tbody tr:hover td{background:var(--panel-2);}
.badge,.chip,.tag{
  border-radius:var(--radius-pill); font-size:11px; font-weight:600; letter-spacing:.04em;
  text-transform:uppercase; padding:3px 10px; border:1px solid transparent;
}
.badge.high{background:rgba(240,70,110,.14); color:var(--high); border-color:rgba(240,70,110,.28);}
.badge.medium{background:rgba(254,206,0,.16); color:var(--medium); border-color:rgba(254,206,0,.34);}
.badge.low{background:var(--panel-2); color:var(--muted); border-color:var(--border);}
.chip{background:var(--panel-2); border-color:var(--border); color:var(--text); text-transform:none; letter-spacing:0;}
.tag,.badge.type{background:var(--accent-soft); color:var(--text); border-color:rgba(254,206,0,.4); text-transform:none; letter-spacing:0;}
.mono,code,pre,.file .path{font-family:var(--font-mono);}
.track,.bar,.meter{border-radius:var(--radius-pill); background:var(--panel-2);}
.track>i,.bar>i,.meter>i{border-radius:var(--radius-pill);}
footer{border-top:1px solid var(--border-subtle); color:var(--muted); font-size:12.5px;}
.dot{border-radius:50%;}
.empty,.empty-state{color:var(--muted);}
.score{background:var(--panel-2);}
.score-num{font-weight:600; letter-spacing:-.04em;}
@media (prefers-reduced-motion:reduce){*{transition:none !important; animation:none !important;}}
"""

_JS = """
(function(){var KEY='codifyre-dbpeek-theme';var btn=document.getElementById('theme-toggle');
try{if(window.localStorage.getItem(KEY)==='light'){document.body.classList.add('light');}}catch(e){}
function label(){btn.textContent=document.body.classList.contains('light')?'Dark mode':'Light mode';}
label();
btn.addEventListener('click',function(){var light=document.body.classList.toggle('light');
try{window.localStorage.setItem(KEY,light?'light':'dark');}catch(e){}label();});})();
"""


def _esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _table_panel(table: TableInfo, sample_limit: int) -> str:
    rows_label = "?" if table.rows is None else f"{table.rows} rows"
    def column_row(column) -> str:
        pk_cell = '<span class="tag pk">pk</span>' if column.primary_key else ""
        return (
            "<tr>"
            f'<td class="mono">{_esc(column.name)}</td>'
            f'<td class="mono">{_esc(column.type or "-")}</td>'
            f'<td>{"yes" if column.not_null else ""}</td>'
            f'<td class="mono">{_esc(column.default or "")}</td>'
            f"<td>{pk_cell}</td>"
            "</tr>"
        )

    columns_rows = "".join(column_row(column) for column in table.columns)
    column_table = (
        '<div class="scroll"><table><thead><tr><th>Column</th><th>Type</th><th>Not null</th>'
        f"<th>Default</th><th></th></tr></thead><tbody>{columns_rows}</tbody></table></div>"
    )

    extras: List[str] = []
    if table.indexes:
        names = ", ".join(
            f"{index.name} ({', '.join(index.columns)}){' unique' if index.unique else ''}"
            for index in table.indexes
        )
        extras.append(f'<div style="padding:8px 14px;color:var(--muted);font-size:12.5px">Indexes: {_esc(names)}</div>')
    if table.foreign_keys:
        keys = ", ".join(f"{key.from_column} to {key.table}({key.to_column})" for key in table.foreign_keys)
        extras.append(f'<div style="padding:8px 14px;color:var(--muted);font-size:12.5px">References: {_esc(keys)}</div>')

    sample_html = ""
    if sample_limit > 0 and table.sample:
        header = list(table.sample[0].keys())
        head = "".join(f"<th>{_esc(name)}</th>" for name in header)
        body_rows = []
        for row in table.sample:
            cells = "".join(
                f'<td class="mono {"null" if row.get(name) is None else ""}">{_esc(_cell(row.get(name)))}</td>'
                for name in header
            )
            body_rows.append(f"<tr>{cells}</tr>")
        sample_html = (
            '<div class="scroll" style="border-top:1px solid var(--border)"><table><thead><tr>'
            f"{head}</tr></thead><tbody>{''.join(body_rows)}</tbody></table></div>"
        )
    elif sample_limit > 0 and table.rows == 0:
        sample_html = '<div style="padding:10px 14px;color:var(--muted)">Empty table.</div>'

    return (
        '<div class="panel">'
        f'<h3><span class="mono">{_esc(table.name)}</span>'
        f'<span class="tag">{_esc(table.kind)}</span>'
        f'<span class="muted">{_esc(rows_label)} &middot; {table.column_count} columns</span></h3>'
        f"{column_table}{''.join(extras)}{sample_html}</div>"
    )


def build_report(info: DbInfo, sample_limit: int = 5, generated_at: Optional[dt.datetime] = None) -> str:
    """Self-contained HTML dashboard, dark by default with a light toggle."""
    stamp = generated_at or dt.datetime.now()
    health = "ok" if info.ok else "check"
    cards = [
        ("File", human_bytes(info.size_bytes), info.path),
        ("Tables", str(info.table_count), f"{info.view_count} view(s)"),
        ("Rows", f"{info.total_rows:,}", "across all tables"),
        ("Integrity", info.integrity, "PRAGMA integrity_check"),
        ("Foreign keys", str(info.foreign_key_violations), "violations found"),
        ("Health", health, f"SQLite {info.sqlite_version}"),
    ]
    card_html = "".join(
        f'<div class="card"><div class="k">{_esc(k)}</div><div class="v">{_esc(v)}</div><div class="n">{_esc(n)}</div></div>'
        for k, v, n in cards
    )

    panels = "".join(_table_panel(table, sample_limit) for table in info.tables)
    if not panels:
        panels = '<div class="panel"><div style="padding:18px;color:var(--muted)">No tables or views found.</div></div>'

    warnings = ""
    if info.errors:
        items = "".join(f'<div style="padding:4px 0">- {_esc(message)}</div>' for message in info.errors)
        warnings = f'<section><h2>Warnings</h2><div class="panel"><div style="padding:14px 16px">{items}</div></div></section>'

    head = (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>dbpeek - SQLite database</title>\n<style>" + _CSS + "</style>\n</head>\n<body>\n"
    )
    body = (
        '<div class="wrap">'
        '<div class="topbar"><div class="brand"><div class="logo">C</div>'
        '<div><div class="brand-name">Codifyre AI</div>'
        f'<div class="brand-sub">dbpeek {_esc(__version__)}</div></div></div>'
        '<div class="spacer"></div>'
        '<button class="toggle" id="theme-toggle" type="button">Light mode</button></div>'
        "<h1>SQLite database</h1>"
        f'<p class="sub">{_esc(info.path)} &middot; generated {_esc(stamp.strftime("%Y-%m-%d %H:%M"))}</p>'
        f'<div class="grid">{card_html}</div>'
        f"<section><h2>Schema</h2>{panels}</section>"
        f"{warnings}"
        "<footer>Built by Codifyre AI &middot; dbpeek " + _esc(__version__)
        + " &middot; MIT licensed &middot; opened read-only: the file is never modified.</footer>"
        "</div>"
    )
    return head + body + "\n<script>" + _JS + "</script>\n</body>\n</html>\n"
