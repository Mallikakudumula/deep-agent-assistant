"""DATABASE tools: the agent discovers the schema itself, then writes its own SQL."""
import re
import sqlite3
from collections import deque
from pathlib import Path

from .recorder import record

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "company.db"
MAX_ROWS = 50
RESULTS: deque = deque(maxlen=8)  # latest successful SQL results, used by show_data (charts / tables)
_COUNTER = [0]
_FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|replace|truncate|vacuum|reindex)\b", re.I)


def _connect():
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)  # read-only at the database level
    con.execute("PRAGMA query_only = ON")
    return con


def _table_names(con) -> list:
    return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def _missing() -> dict:
    return {"ok": False, "error": "Database file not found. Run: python setup_data.py"}


# ------------------------------------------------------------------ list_tables
def list_tables_data() -> dict:
    out = {"kind": "tables", "ok": True, "tables": [], "error": None}
    if not DB_PATH.exists():
        return {**out, **_missing()}
    con = _connect()
    for name in _table_names(con):
        cols = [r[1] for r in con.execute(f'PRAGMA table_info("{name}")')]
        n = con.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
        out["tables"].append({"name": name, "rows": n, "columns": cols})
    con.close()
    return out


def list_tables() -> str:
    d = record("list_tables", list_tables_data())
    if d.get("error"):
        return f"ERROR: {d['error']}"
    return "\n".join(f"- {t['name']} ({t['rows']} rows): {', '.join(t['columns'])}" for t in d["tables"])


# ------------------------------------------------------------------ describe_table
def describe_table_data(table: str) -> dict:
    out = {"kind": "schema", "ok": False, "table": table, "columns": [], "sample_rows": [], "error": None}
    if not DB_PATH.exists():
        return {**out, **_missing()}
    con = _connect()
    names = _table_names(con)
    if table not in names:
        con.close()
        out["error"] = f"Unknown table '{table}'. Available tables: {', '.join(names)}"
        return out
    out["columns"] = [{"name": r[1], "type": r[2] or "TEXT", "primary_key": bool(r[5])} for r in con.execute(f'PRAGMA table_info("{table}")')]
    cur = con.execute(f'SELECT * FROM "{table}" LIMIT 3')
    out["sample_columns"] = [d[0] for d in cur.description]
    out["sample_rows"] = [list(r) for r in cur.fetchall()]
    out["ok"] = True
    con.close()
    return out


def describe_table(table: str) -> str:
    d = record("describe_table", describe_table_data(table))
    if d.get("error"):
        return f"ERROR: {d['error']}"
    cols = "\n".join(f"- {c['name']} ({c['type']}){' PRIMARY KEY' if c['primary_key'] else ''}" for c in d["columns"])
    sample = "\n".join(" | ".join(str(v) for v in r) for r in d["sample_rows"])
    return f"Table {d['table']}\nColumns:\n{cols}\nSample rows ({' | '.join(d['sample_columns'])}):\n{sample}"


# ------------------------------------------------------------------ run_sql_query
def _strip_literals(sql: str) -> str:
    return re.sub(r"'(?:[^']|'')*'", "''", sql)


def run_sql_query_data(sql: str) -> dict:
    out = {"kind": "sql", "ok": False, "sql": (sql or "").strip(), "columns": [], "rows": [], "error": None, "truncated": False}
    if not DB_PATH.exists():
        return {**out, **_missing()}
    cleaned = re.sub(r"/\*.*?\*/|--[^\n]*", " ", out["sql"], flags=re.S).strip().rstrip(";").strip()
    bare = _strip_literals(cleaned)
    if not cleaned:
        out["error"] = "Empty SQL query."
    elif not re.match(r"^(select|with)\b", cleaned, re.I):
        out["error"] = "Only a read-only SELECT statement is allowed."
    elif ";" in bare:
        out["error"] = "Only ONE statement is allowed."
    elif _FORBIDDEN.search(bare):
        out["error"] = "This statement would change the database. Only read-only SELECT queries are allowed."
    if out["error"]:
        return out
    try:
        con = _connect()
        cur = con.execute(cleaned)
        rows = cur.fetchmany(MAX_ROWS + 1)
        out["truncated"] = len(rows) > MAX_ROWS
        out["rows"] = [list(r) for r in rows[:MAX_ROWS]]
        out["columns"] = [d[0] for d in cur.description] if cur.description else []
        out["ok"] = True
        _COUNTER[0] += 1
        out["id"] = _COUNTER[0]
        RESULTS.append(out)
        con.close()
    except sqlite3.Error as e:
        out["error"] = f"SQL error: {e}. Use list_tables / describe_table to check names."
    return out


def run_sql_query(sql: str) -> str:
    d = record("run_sql_query", run_sql_query_data(sql))
    if d["error"]:
        return f"ERROR: {d['error']}"
    if not d["rows"]:
        return "No rows returned."
    cols, rows = d["columns"], d["rows"]
    widths = [max(len(str(c)), *(len(str(r[i])) for r in rows)) for i, c in enumerate(cols)]
    lines = [" | ".join(str(c).ljust(widths[i]) for i, c in enumerate(cols)), "-+-".join("-" * w for w in widths)]
    lines += [" | ".join(str(v).ljust(widths[i]) for i, v in enumerate(r)) for r in rows]
    lines.append(f"({len(rows)} row(s){', more rows exist - add a LIMIT or filter' if d['truncated'] else ''}) [result id {d['id']}]")
    return "\n".join(lines)


def get_result(result_id=None):
    """The latest SQL result, or the one with the given id."""
    if not RESULTS:
        return None
    if result_id in (None, 0, ""):
        return RESULTS[-1]
    return next((r for r in RESULTS if r["id"] == int(result_id)), None)


def reset_results() -> None:
    RESULTS.clear()


def schema_brief() -> str:
    """Compact schema text for the system prompt: tables, columns and the allowed values of short text columns.
    With this in the prompt the agent can write correct SQL immediately (no list_tables / describe_table round trips)."""
    if not DB_PATH.exists():
        return "(database not created yet - run setup_data.py)"
    con = _connect()
    lines = []
    for name in _table_names(con):
        cols = []
        for _, cname, ctype, *_ in con.execute(f'PRAGMA table_info("{name}")'):
            desc = f"{cname} {ctype or 'TEXT'}"
            if (ctype or "TEXT").upper().startswith("TEXT"):
                vals = [r[0] for r in con.execute(f'SELECT DISTINCT "{cname}" FROM "{name}" WHERE "{cname}" IS NOT NULL LIMIT 9')]
                if 0 < len(vals) <= 8 and all(len(str(v)) <= 20 for v in vals) and cname not in ("name",):
                    desc += " {" + " | ".join(str(v) for v in vals) + "}"
            cols.append(desc)
        n = con.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
        lines.append(f"- {name} ({n} rows): " + ", ".join(cols))
    con.close()
    return "\n".join(lines)
