# Deep Agent Assistant v2.2.1

An LLM-driven **LangChain Deep Agent** that answers questions from a **database**, **documents (PDF / Word / text)** and the **web**,
shows **graphs, charts and dashboards**, and builds interactive interfaces with the complete **A2UI v0.8** protocol.
The LLM decides everything (which tools to call, which chart to draw); there are no hard-coded rules, SQL templates or canned answers.
The page shows the whole flow live: question -> skill -> tool -> source -> interface -> answer. Chat history stores the original event stream for each completed turn, including A2UI messages and tool-result details, so charts and interfaces can be replayed when a conversation is reopened.

Release **2.2.1** (2026-12-08). See [CHANGELOG.md](CHANGELOG.md). The number is shown in the sidebar, in *About & version*,
at `/api/version` and in the page title.

## Quick start (Windows)
1. Install Python 3.11+.
2. Double-click **run.bat** (creates `.venv`, installs packages, builds the sample database, starts the app).
3. Open **http://127.0.0.1:5000**, click **Settings**, choose **Groq** or **Ollama**, configure the selected provider, and ask a question.

Manual way:

    cd "<your extracted project folder>\deep agent"
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    if (-not (Test-Path "data\company.db")) { python setup_data.py }
    python app.py

### Language model providers
This build supports two provider choices in **Settings**:

- **Groq (cloud):** model `groq:openai/gpt-oss-120b`; requires a Groq API key (`GROQ_API_KEY`). The key entered in Settings stays in process memory only.
- **Ollama (local):** default model `ollama:qwen2.5:7b`; no API key required. Install Ollama, start its local service, and pull the model with `ollama pull qwen2.5:7b`.

Install both integrations through `pip install -r requirements.txt`. Groq is the default provider; users can switch between Groq and Ollama in Settings. Local Ollama speed depends on the computer and model size.

## Graphs, charts and dashboards
Ask "Show product stock as a chart", "Compare average salary by department as a bar chart", "Show orders by status as a pie chart",
"Show quantity ordered per day as a line chart". The agent runs one SQL query and calls **`show_data`**, which builds the chart from
the real rows (the model never retypes numbers):

| Chart | Use it for |
|---|---|
| Bar (horizontal) | rankings, long labels |
| Column | a few categories side by side |
| Line / Area | change over time, several series |
| Pie / Donut | share of a whole |
| Dashboard | stat cards (rows, total, average, highest, lowest) + Chart / Table tabs |

All charts are accessible SVG (tooltips, legends, axes, dark-mode aware) with **CSV, SVG and PNG export**; tables are sortable.
Every SQL result in *Sources used* also has a **View as** switcher (Table / Bar / Column / Line / Pie) with column pickers, so any query
can be charted even when the agent did not.

## A2UI: complete v0.8 implementation
[A2UI](https://a2ui.org) lets an agent describe a user interface as **data**; the client draws it with its own trusted components.

    Agent --show_data / render_ui--> validator (agent_tools/a2ui.py) --stream--> renderer (static/a2ui.js)
      ^                                  | error text goes back to the agent            |
      '---- userAction (button press, verified against the stored interface) <---------'
      '---- error (renderer problems are reported to the agent on its next turn) <------'

* **Messages:** `beginRendering` (with `catalogId`, `styles`), `surfaceUpdate`, `dataModelUpdate`, `deleteSurface`; bound values
  (`literalString/Number/Boolean/Array`, `path`, both = initialise + bind); `explicitList` and `template` children; component `weight`;
  `userAction` with timestamp; client capabilities (`/api/a2ui/capabilities`) and client error reports.
* **Standard catalog, all 18 components:** Text (safe mini-markdown), Image, Icon (full icon set), Video, AudioPlayer, Row, Column, List,
  Card, Tabs, Divider, Modal, Button, CheckBox, TextField (shortText, longText, number, date, obscured, `validationRegexp`),
  DateTimeInput, MultipleChoice, Slider.
* **Custom catalog (8):** DataTable, BarChart, ColumnChart, LineChart, PieChart, Stat, Badge, Callout.
* **Safety:** only catalog components and known properties are accepted (limits: 120 components, depth 14, 60 messages, 6 surfaces,
  2000 characters, 50 table rows); text is inserted with DOM nodes (never HTML); media only from allowed hosts over https
  (`A2UI_MEDIA_HOSTS`, default `upload.wikimedia.org`, plus small `data:` images) so interface data cannot leak through URLs;
  regular expressions with nested repetition are refused; button actions are checked on the server against the stored interface
  (unknown button, changed action name, extra data, oversized values are refused); action data reaches the agent as data, not instructions.
* This is an independent implementation of v0.8; it was not run against Google's official Lit / Angular / Flutter renderers.

**Adding a component:** add it to `CATALOG` (`agent_tools/a2ui.py`), its renderer and name to `static/a2ui.js`, and describe it in
`skills/a2ui-interface/SKILL.md`. The tests fail if the three are out of sync.

## Why answers are faster in v2
Our own code adds well under 1 ms per question (measured: median 0.3 ms for SQL + validation + event conversion), so the time is
LLM round trips. v2 removes most of them:
* **Schema in the prompt** (tables, columns, allowed values) - no `list_tables` / `describe_table` calls.
* **Parallel tool calls** and "read a skill only when needed" - no extra step just to read instructions.
* **`show_data`**: a chart takes a few tokens of arguments instead of a page of JSON written by the model.
* **Fast default models**, **warm-up at start-up** (document index and agent graph are built in the background), **web cache** (10 min)
  with short timeouts, a **time limit** (default 300 s; change it in Settings or with `AGENT_TIMEOUT`) and a step limit so a confused agent cannot run forever.
* A typical data question is designed to need about 3 model calls (query, chart, answer) instead of about 6. Real timings depend on the
  model and network; they were not measured with a live LLM during development.

## The 10 custom tools (all written in this project)
| Source | Tool | What it does |
|---|---|---|
| Database | `run_sql_query` | ONE read-only SELECT (read-only connection, write keywords blocked, max 50 rows) |
| | `list_tables`, `describe_table` | schema discovery (only needed if a query fails: the schema is in the prompt) |
| Charts | `show_data` | chart / table / dashboard from the latest SQL result (+ follow-up buttons) |
| Documents | `search_documents` | our own **BM25** ranking over PDF / Word / Markdown / text sections |
| | `list_documents`, `read_document` | list files, read a whole file (path-traversal safe) |
| Web | `web_search`, `fetch_webpage` | DuckDuckGo with Wikipedia as backup; page text extraction; local/private addresses blocked; cached |
| Interface | `render_ui` | custom A2UI interfaces (forms, tabs, media, layouts) |

Skills (`skills/*/SKILL.md`): `database-search`, `document-search`, `web-search`, `multi-source-answer`, `a2ui-interface`, `data-visualization`.

## What you see
- **Question relates to** chips and a **live flow diagram** (Question -> Deep Agent -> Skill -> Tool -> Source -> A2UI interface -> Answer)
- A live **Working... 2.4 s** timer, then **Completed in 3.1 s**; processing steps with exact tool inputs
- The **answer**, the **agent-generated interface** (charts, stats, tables, buttons) and **Sources used** with the View-as switcher
- Pressing a button in an interface sends a verified action to the agent, which updates the interface in place
- Sidebar: sources, skills, documents (drag and drop PDF / Word / text), **About & version**; shortcut `/` focuses the message box

## Project structure
    app.py               Flask server (/api/ask streams events; /api/version, /api/health, /api/a2ui/*)
    engine.py            Runs the agent, events, fixed Groq model, warm-up, time limit
    agent.py, prompts.py create_deep_agent(model, 10 tools, prompt with schema, skills)
    version.py           the release number (single source of truth) ; CHANGELOG.md
    agent_tools/         database.py, documents.py (BM25), web.py (cached), visualize.py (show_data), a2ui.py (catalog + validator)
    skills/              6 SKILL.md files
    templates/, static/  index.html, app.js, a2ui.js (renderer + SVG charts), style.css
    documents/, data/    sample documents; company.db is created by setup_data.py
    tests/               automated tests (run without any API key)

## Settings (environment or `.env`)
`GROQ_API_KEY`, `AGENT_TIMEOUT` (default 300), `A2UI_MEDIA_HOSTS`, `PORT`.

## Tests
    python -m unittest discover -s tests -v
Tests cover SQL safety, BM25 ranking, web parsing + a real local HTTP fetch, cache, the validator for every one of the 26 components,
media and catalog rules, forged actions, `show_data` against real query results, version consistency, and the engine (scripted fake
agents call the real tools). 14 browser tests render every component, charts, forms, modal, sorting, CSV and the media policy; they are
skipped unless Playwright is installed (`pip install playwright && playwright install chromium`).
The LLM itself is not part of the automated tests: try the example questions with your key to verify end to end.

## Troubleshooting
| Problem | Fix |
|---|---|
| "No Groq API key configured" | Add your Groq API key in Settings or set `GROQ_API_KEY` in `.env` |
| "deepagents package is not installed" | `pip install -r requirements.txt` |
| "Install the provider package" | Run `pip install -r requirements.txt` to install `langchain-groq` |
| "rate limit or no credits" / "no permission for this model" | Check your Groq account usage, credits, and access to GPT-OSS 120B |
| "request is larger than this model or plan allows per minute" (often Groq free plan) | Wait a minute, click New chat, or ask a shorter question |
| "This application is configured to use Groq only" | Paste a Groq API key beginning with `gsk_` |
| Model rejected / 404 | Check Groq model availability and confirm your account has access to GPT-OSS 120B |
| Answers feel slow | Ask a shorter question; check the "Time limit" in Settings; review Groq service status |
| "Stopped after N seconds" | Raise **Time limit** in Settings (30 s to 30 min) or set `AGENT_TIMEOUT`; simpler questions may help |
| "Interface not shown" in the steps | Normal: the agent receives the reason and usually fixes it. Repeats mean the model is too small for A2UI JSON |
| Image / video "not shown" | The host is not allowed; add it to `A2UI_MEDIA_HOSTS` |
| No chart appears for a data answer | Ask "show it as a chart", or use *View as* in Sources used |
| Web search says unavailable | No internet or DuckDuckGo blocked it; the agent says so instead of guessing |
| Port 5000 busy | Set `PORT=5001` and run again |


## Conversation history

The browser UI saves completed conversations in `data/chat_history.json`. Previous chats appear in the Chat history section of the sidebar. You can open a chat and continue it, start a new chat, rename a chat, or delete one. Conversation history is stored locally on this computer and is not encrypted; do not use this local demo for sensitive information.
