"""show_data: turns the latest SQL result into a chart, table or dashboard in ONE fast tool call.

The LLM only sends a few words (title, view, chart type, which columns). The server builds the A2UI messages from the
real query rows, so the numbers are exact (never retyped by the model) and the call is quick (a few tokens instead of a
page of JSON). The messages go through the same validator as render_ui."""
import json

from . import a2ui, database
from .recorder import record

CHART_TYPES = {"bar": "BarChart", "column": "ColumnChart", "line": "LineChart", "area": "LineChart", "pie": "PieChart", "donut": "PieChart"}
VIEWS = ("dashboard", "chart", "table")
_COUNTER = [0]


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def fmt(n) -> str:
    """Readable number: Indian digit grouping for big values, at most 2 decimals."""
    if isinstance(n, float):
        n = round(n, 2)
        if n == int(n):
            n = int(n)
    if _is_num(n) and abs(n) >= 10000:
        s = f"{abs(n):.2f}".rstrip("0").rstrip(".") if isinstance(n, float) else str(abs(n))
        whole, _, frac = s.partition(".")
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        out = ",".join(groups + [tail]) + (f".{frac}" if frac else "")
        return ("-" if n < 0 else "") + out
    return str(n)


CURRENCY = {"rs", "inr", "usd", "eur", "gbp", "$", "\u20b9", "\u20ac", "\u00a3"}
RATIO_WORDS = ("avg", "average", "mean", "rate", "ratio", "percent", "pct", "price", "score", "per_")


def with_unit(text: str, unit: str) -> str:
    """Currency goes before the number (Rs. 12,90,000); other units after it (500 units)."""
    if not unit:
        return text
    return f"{unit} {text}" if unit.rstrip(".").lower() in CURRENCY and len(unit) > 1 else (f"{unit}{text}" if unit in CURRENCY else f"{text} {unit}")


def _is_ratio(col: str) -> bool:
    c = col.lower()
    return any(w in c for w in RATIO_WORDS)


def _text(i, s, hint=None):
    props = {"text": {"literalString": s}}
    if hint:
        props["usageHint"] = hint
    return {"id": i, "component": {"Text": props}}


def _follow_ups(raw) -> list:
    if isinstance(raw, str):
        raw = [x for x in raw.replace("\n", "|").split("|")]
    items = [str(x).strip()[:60] for x in (raw or []) if str(x).strip()]
    return items[:3]


def _split_cols(raw) -> list:
    if isinstance(raw, list):
        return [str(c).strip() for c in raw if str(c).strip()]
    return [c.strip() for c in str(raw or "").split(",") if c.strip()]


def show_data_data(title="", view="dashboard", chart="bar", label_column="", value_columns="", unit="", follow_ups="", result_id=0) -> dict:
    out = {"kind": "a2ui", "ok": False, "error": None, "messages": [], "surfaces": [], "components": 0, "title": title, "view": view, "chart": chart, "facts": ""}
    res = database.get_result(result_id)
    if not res:
        out["error"] = "There is no SQL result to show. Call run_sql_query first, then show_data."
        return out
    cols, rows = res["columns"], res["rows"]
    if not rows:
        out["error"] = "The query returned no rows, so there is nothing to chart. Tell the user no data was found."
        return out
    view, chart = (view or "dashboard").lower(), (chart or "bar").lower()
    if view not in VIEWS:
        out["error"] = f"view must be one of {', '.join(VIEWS)}"
        return out
    if chart not in CHART_TYPES:
        out["error"] = f"chart must be one of {', '.join(CHART_TYPES)}"
        return out
    numeric = [c for i, c in enumerate(cols) if all(_is_num(r[i]) or r[i] is None for r in rows) and any(r[i] is not None for r in rows)]
    idx = {c: i for i, c in enumerate(cols)}
    label_col = (label_column or "").strip()
    if not label_col:
        label_col = next((c for c in cols if c not in numeric), cols[0])
    if label_col not in idx:
        out["error"] = f"label_column '{label_col}' is not in the result. Columns: {', '.join(cols)}"
        return out
    vcols = _split_cols(value_columns)
    if not vcols:
        pref = [c for c in numeric if c != label_col and c.lower() != "id" and not c.lower().endswith("_id")]
        vcols = pref[:1] or [c for c in numeric if c != label_col][:1]
    bad = [c for c in vcols if c not in idx or c not in numeric]
    if bad:
        out["error"] = f"value_columns {bad} must be numeric columns of the result. Numeric columns: {', '.join(numeric) or 'none'}"
        return out
    has_chart = bool(vcols)
    if view == "chart" and not has_chart:
        out["error"] = f"This result has no numeric column to chart (columns: {', '.join(cols)}). Use view='table'."
        return out

    title = (title or "Results").strip()[:100]
    unit = (unit or "").strip()[:20]
    labels_all = [str(r[idx[label_col]]) for r in rows]
    facts = [f"{len(rows)} rows"]
    comps, note = [], ""

    # ----- chart component
    chart_id = None
    if has_chart:
        main = vcols[0]
        vals_all = [r[idx[main]] or 0 for r in rows]
        ctype = CHART_TYPES[chart]
        labels, series_vals = labels_all, [[r[idx[c]] or 0 for r in rows] for c in vcols]
        pretty = lambda c: c.replace("_", " ").title()  # noqa: E731
        chart_title = title if view == "chart" else ", ".join(pretty(c) for c in vcols[:4])
        if ctype in ("BarChart", "ColumnChart"):
            if len(labels) > 20:
                labels, series_vals, note = labels[:20], [series_vals[0][:20]], "Showing the first 20 rows in the chart."
            else:
                series_vals = [series_vals[0]]
            props = {"title": {"literalString": chart_title}, "labels": labels, "values": series_vals[0]}
        elif ctype == "LineChart":
            if len(labels) > 60:
                labels, series_vals, note = labels[:60], [s[:60] for s in series_vals], "Showing the first 60 rows in the chart."
            props = {"title": {"literalString": chart_title}, "labels": labels,
                     "series": [{"name": c.replace("_", " ").title(), "values": s} for c, s in zip(vcols[:4], series_vals)]}
            if chart == "area":
                props["area"] = True
        else:  # pie / donut
            vals = series_vals[0]
            if min(vals) < 0:
                out["error"] = "A pie chart cannot show negative values. Use chart='bar' or 'column'."
                return out
            pairs = sorted(zip(labels, vals), key=lambda p: -p[1])
            if len(pairs) > 12:
                rest = sum(v for _, v in pairs[11:])
                pairs, note = pairs[:11] + [("Other", rest)], "Smaller slices are grouped as Other."
            if sum(v for _, v in pairs) <= 0:
                out["error"] = "All values are zero, so a pie chart cannot be drawn. Use view='table'."
                return out
            labels, vals = [p[0] for p in pairs], [p[1] for p in pairs]
            props = {"title": {"literalString": chart_title}, "labels": labels, "values": vals}
            if chart == "donut":
                props["donut"] = True
        if unit:
            props["unit"] = unit
        chart_id = "chart"
        comps.append({"id": chart_id, "component": {ctype: props}})
        # facts for the agent (so it can write the short answer without another call)
        pairs_all = list(zip(labels_all, vals_all))
        hi, lo = max(pairs_all, key=lambda p: p[1]), min(pairs_all, key=lambda p: p[1])
        total = sum(vals_all)
        facts += [f"{main}: " + ("" if _is_ratio(main) else f"total {fmt(total)}, ") + f"average {fmt(total / len(vals_all))}, highest {hi[0]} ({fmt(hi[1])}), lowest {lo[0]} ({fmt(lo[1])})"]

    # ----- table component
    table_id = None
    if view in ("table", "dashboard"):
        tcols = cols[:8]
        trows = [[(c if not isinstance(c, str) else c[:200]) for c in r[:8]] for r in rows[:50]]
        table_id = "table"
        table_props = {"columns": tcols, "rows": trows}
        table_props["title"] = {"literalString": title if view == "table" else "All rows"}
        comps.append({"id": table_id, "component": {"DataTable": table_props}})

    # ----- stats
    stat_ids = []
    if view == "dashboard":
        stats = [("Rows", fmt(len(rows)), None)]
        if has_chart:
            main = vcols[0]
            vals_all = [r[idx[main]] or 0 for r in rows]
            hi = max(zip(labels_all, vals_all), key=lambda p: p[1])
            lo = min(zip(labels_all, vals_all), key=lambda p: p[1])
            if not _is_ratio(main):  # adding up averages / prices / rates would be meaningless
                stats.append((f"Total {main.replace('_', ' ')}", fmt(sum(vals_all)), None))
            stats += [("Average", fmt(sum(vals_all) / len(vals_all)), None), ("Highest", fmt(hi[1]), hi[0]), ("Lowest", fmt(lo[1]), lo[0])]
        for i, (lab, val, hint) in enumerate(stats):
            props = {"label": {"literalString": lab}, "value": {"literalString": with_unit(val, unit) if lab != "Rows" else val}}
            if hint:
                props["hint"] = {"literalString": hint[:60]}
            comps.append({"id": f"st{i}", "component": {"Stat": props}})
            stat_ids.append(f"st{i}")

    # ----- layout (a dashboard has a heading; a single chart / table carries the title itself)
    root_children = []
    if view == "dashboard":
        root_children.append("title")
        comps.append(_text("title", title, "h3"))
        comps.append({"id": "stats", "component": {"Row": {"children": {"explicitList": stat_ids}, "distribution": "spaceAround"}}})
        root_children.append("stats")
        if chart_id:
            comps.append({"id": "tabs", "component": {"Tabs": {"tabItems": [{"title": {"literalString": "Chart"}, "child": chart_id},
                                                                             {"title": {"literalString": "Table"}, "child": table_id}]}}})
            root_children.append("tabs")
        else:
            root_children.append(table_id)
    elif view == "chart":
        root_children.append(chart_id)
    else:
        root_children.append(table_id)
    if note:
        comps.append(_text("note", note, "caption"))
        root_children.append("note")
    fu = _follow_ups(follow_ups)
    if fu:
        ids = []
        for i, label in enumerate(fu):
            comps.append({"id": f"fu{i}", "component": {"Button": {"child": f"fu{i}_t", "action": {"name": "follow_up", "context": [{"key": "question", "value": {"literalString": label}}]}}}})
            comps.append(_text(f"fu{i}_t", label))
            ids.append(f"fu{i}")
        comps.append({"id": "fus", "component": {"Row": {"children": {"explicitList": ids}}}})
        root_children.append("fus")
    comps.append({"id": "root", "component": {"Column": {"children": {"explicitList": root_children}}}})

    _COUNTER[0] += 1
    sid = f"view-{_COUNTER[0]}"
    msgs = []
    existing = a2ui.surfaces_summary()
    if len(existing) >= a2ui.LIMITS["surfaces"]:
        msgs.append({"deleteSurface": {"surfaceId": existing[0]["surfaceId"]}})  # make room: drop the oldest interface
    msgs += [{"surfaceUpdate": {"surfaceId": sid, "components": comps}},
             {"beginRendering": {"surfaceId": sid, "root": "root", "styles": {"primaryColor": "#4F46E5"}}}]
    applied = a2ui.apply_messages(msgs)
    out.update(applied)
    out.update(title=title, view=view, chart=chart, facts="; ".join(facts), result_id=res.get("id"), sql=res.get("sql"))
    return out


def show_data(title: str = "", view: str = "dashboard", chart: str = "bar", label_column: str = "", value_columns: str = "",
              unit: str = "", follow_ups: str = "", result_id: int = 0) -> str:
    d = record("show_data", show_data_data(title, view, chart, label_column, value_columns, unit, follow_ups, result_id))
    if d["error"]:
        return f"ERROR: {d['error']}"
    return (f"OK: {d['view']} '{d['title']}' shown to the user (surface {', '.join(d['surfaces'])}). Data: {d['facts']}. "
            "Do not repeat the table or chart in text. Write a short answer (1-3 sentences) that names the source.")
