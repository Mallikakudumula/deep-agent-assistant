"""Builds the Deep Agent (LangChain `deepagents`): 10 custom tools + 6 skill files + a speed-tuned system prompt.
The LLM decides everything: which tools to call, in what order, what chart or interface to show, and how to answer."""
from pathlib import Path

from langchain_core.tools import tool

from agent_tools import a2ui, database, documents, visualize, web
from prompts import TOOL_NAMES, system_prompt

BASE = Path(__file__).parent
@tool
def list_tables() -> str:
    """List every table in the company database with row counts and column names. Only needed if a query fails."""
    return database.list_tables()


@tool
def describe_table(table: str) -> str:
    """Show the columns, types and 3 sample rows of one database table. Only needed if a query fails."""
    return database.describe_table(table)


@tool
def run_sql_query(sql: str) -> str:
    """Run ONE read-only SQLite SELECT query on the company database and return the rows (max 50). The result can then be charted with show_data."""
    return database.run_sql_query(sql)


@tool
def list_documents() -> str:
    """List the company documents that can be searched (PDF, Word, Markdown, text files)."""
    return documents.list_documents()


@tool
def search_documents(query: str) -> str:
    """Search all company documents by keywords. Returns the best matching passages with file name and section."""
    return documents.search_documents(query)


@tool
def read_document(filename: str) -> str:
    """Read the full text of one company document, using a file name from list_documents or search_documents."""
    return documents.read_document(filename)


@tool
def web_search(query: str) -> str:
    """Search the public internet. Returns titles, snippets and URLs. Use only for public or up-to-date information."""
    return web.web_search(query)


@tool
def fetch_webpage(url: str) -> str:
    """Download one web page (a URL from web_search) and return its readable text."""
    return web.fetch_webpage(url)


@tool
def show_data(title: str, view: str = "dashboard", chart: str = "bar", label_column: str = "", value_columns: str = "",
              unit: str = "", follow_ups: str = "") -> str:
    """Show the latest run_sql_query result to the user as a chart, table or dashboard (the numbers come from the real rows).
    view: dashboard | chart | table. chart: bar | column | line | area | pie | donut.
    label_column: column for the categories or x axis. value_columns: numeric column(s), comma separated (several = several lines).
    unit: short unit such as 'units' or 'Rs.'. follow_ups: up to 3 short follow-up questions separated by '|' (shown as buttons)."""
    return visualize.show_data(title, view, chart, label_column, value_columns, unit, follow_ups)


@tool
def render_ui(messages: str) -> str:
    """Show a custom interactive interface (forms, inputs, tabs, media, layouts) using A2UI v0.8 JSON messages:
    beginRendering, surfaceUpdate, dataModelUpdate, deleteSurface. Read the a2ui-interface skill first.
    For charts and tables of query results use show_data instead. Returns OK, or the problems to fix (then resend all messages)."""
    return a2ui.render_ui(messages)


TOOLS = [run_sql_query, search_documents, web_search, show_data, list_tables, describe_table, list_documents, read_document,
         fetch_webpage, render_ui]
assert tuple(t.name for t in TOOLS) == TOOL_NAMES, "keep prompts.TOOL_NAMES in sync with TOOLS"


def build_agent(model: str):
    from deepagents import create_deep_agent
    from deepagents.backends import FilesystemBackend

    return create_deep_agent(
        model=model,
        tools=TOOLS,
        system_prompt=system_prompt(),
        skills=["/skills/"],  # every skills/<name>/SKILL.md
        backend=FilesystemBackend(root_dir=str(BASE), virtual_mode=True),
    )
