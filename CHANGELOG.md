# Changelog

All notable changes to Deep Agent Assistant. Versions follow [Semantic Versioning](https://semver.org).
(Versions 1.x were internal iterations, numbered after the fact.)

## [2.2.1] - 2026-12-08
### Added
- Groq and Ollama provider selection in Settings; Ollama defaults to Qwen 2.5 7B.
- Chat history stores and replays original per-turn events, including A2UI visualizations and structured tool results. Older text-only history remains readable.
### Changed
- Agent context now carries only the latest six messages to reduce oversized requests.
- Updated setup documentation and added `langchain-ollama`.

## [2.2.0] - 2026-12-08
### Added
- Persistent browser chat history: conversations are saved locally, can be reopened and continued, and can be renamed or deleted.
### Changed
- Simplified model configuration to one provider (Groq) and one model (OpenAI GPT-OSS 120B). The provider/model selectors and custom model field were removed to prevent unsupported configurations.
- The Groq API key can be entered in Settings or configured through `GROQ_API_KEY` in `.env`.
- Updated the Windows launcher so it creates the sample database only when it is missing, preserving existing database data.

## [2.1.0] - 2026-12-07
### Added
- **Grok (xAI) as a fourth cloud provider.** Pick *xAI (Grok)* in Settings: **Grok 4.3** (fast, default for xAI) or **Grok 4.7** (most capable).
  Key: `XAI_API_KEY`; package: `langchain-xai`; model names look like `xai:grok-4.3`. If only `XAI_API_KEY` is set, Grok is used automatically.
- A custom model typed in Settings without `provider:` (for example `grok-4.3`, or `llama3.1` for Ollama) now gets the chosen provider's prefix automatically.
- Clear messages when the provider reports a rate limit / no credits, or no permission for a model.
### Changed
- The model name is also recognised without a prefix (`claude...`, `gpt...`, `gemini...`, `grok...`), so a missing key is reported before the first question.
- `run.bat` and the page header show the correct version.

## [2.0.1] - 2026-12-07
### Changed
- The time limit per question is now **300 seconds** by default (was 120) and can be changed in **Settings** (30 s to 30 min) or with `AGENT_TIMEOUT`.
- The live timer shows the limit ("Working... 42.0s of 300s limit").

## [2.0.0] - 2026-12-05
### Added
- **Complete A2UI v0.8 client and validator**: all 18 standard components (Text, Image, Icon, Video, AudioPlayer, Row, Column,
  List, Card, Tabs, Divider, Modal, Button, CheckBox, TextField, DateTimeInput, MultipleChoice, Slider), the full icon set,
  `weight`, `catalogId`, `literalArray`, `validationRegexp`, `userAction` with timestamp, client capabilities and client error reports.
- **Charts and graphs**: bar, column, line, area, pie and donut charts, drawn as accessible SVG with tooltips and legends,
  plus stat cards and sortable tables. CSV / SVG / PNG export.
- **`show_data` tool**: builds a chart, table or dashboard from the latest SQL result in one fast call (no JSON written by the LLM).
- **"View as" switcher** on every SQL result in *Sources used* (Table, Bar, Column, Line, Pie).
- Version number in the UI, an About dialog, `/api/version` and `/api/health`.
- Model presets (Fast / Balanced / Best) and a live "working" timer.
### Changed
- **Much faster answers**: the database schema is in the prompt, independent tool calls run in parallel, charts no longer need the
  LLM to write JSON, the agent is warmed up at start-up, web results are cached, and a time limit stops runaway runs.
- Default models are the fast tier of each provider.

## [1.5.0]
- Deep Agent with 9 custom tools (database, BM25 document search, web search/fetch, `render_ui`), skills and A2UI v0.8 subset (16 components).
- Flask web UI with live flow diagram, step timeline and sources panel.

## [1.0.0]
- First working demo: web UI, sample database, PDF/Word/text search, offline rule-based mode.


## 2.2.1 (2026-12-08)
- Added Groq and Ollama provider selection in Settings.
- Added the `langchain-ollama` integration and a default local Qwen 2.5 7B model.
- Chat history now stores and replays original turn events, including A2UI visualizations and structured tool results; legacy text-only histories remain readable.
- Reduced carried conversation context to the most recent six messages to help limit oversized provider requests.
