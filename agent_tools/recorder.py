"""Remembers the STRUCTURED result of each tool call so the web UI can show full details
(SQL tables, document passages, web links) while the LLM only receives plain text."""
import threading
from collections import deque

_RECENT: deque = deque(maxlen=100)
_LOCK = threading.Lock()


def record(tool: str, data: dict) -> dict:
    with _LOCK:
        _RECENT.append((tool, data))
    return data


def pop_record(tool: str):
    """Oldest unclaimed record for this tool name (tool calls are consumed in order)."""
    with _LOCK:
        for i, (t, d) in enumerate(_RECENT):
            if t == tool:
                del _RECENT[i]
                return d
    return None


def clear() -> None:
    with _LOCK:
        _RECENT.clear()
