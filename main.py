"""Command-line version (same engine as the web UI).

  python main.py                 interactive chat
  python main.py -q "question"   single question
  python main.py --demo          ask every sample question
"""
import argparse
import sys

import engine
from agent_tools import database


def show(question: str) -> None:
    for e in engine.run(question):
        t = e["type"]
        if t == "start":
            print(f"  model: {e.get('model')}")
        elif t == "route":
            print(f"  [source] {', '.join(e['sources'])}")
        elif t == "plan":
            print("  [plan]   " + " | ".join(e["items"]))
        elif t == "skill":
            print(f"  [skill]  {e['name']}")
        elif t == "tool_call":
            print(f"  [tool]   {e['tool']}({e['input'][:100]!r})")
        elif t == "tool_result":
            print(f"  [result] {e['summary']}")
        elif t == "a2ui":
            print(f"  [ui]     interface built (A2UI): {e['summary']}  (open the web UI to see and use it)")
        elif t == "a2ui_error":
            print(f"  [ui]     interface rejected, the agent can fix it: {e['message'][:120]}")
        elif t in ("step", "notice"):
            print(f"  [step]   {e.get('title') or e.get('message')}")
        elif t == "error":
            print(f"  [error]  {e['message']}")
        elif t == "answer":
            print("\n" + e["text"].replace("**", "") + "\n")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--demo", action="store_true")
    p.add_argument("-q", "--question")
    a = p.parse_args()
    if not database.DB_PATH.exists():
        print("Database not found. Run: python setup_data.py")
        sys.exit(1)
    st = engine.live_status()
    print(("Model: " + st["model"]) if st["ready"] else "NOT READY: " + st["reason"])
    if not st["ready"]:
        sys.exit(1)
    if a.demo:
        for s in engine.SAMPLES:
            print("=" * 78 + f"\nQ: {s['text']}\n" + "-" * 78)
            show(s["text"])
        return
    if a.question:
        show(a.question)
        return
    print("Ask anything. Type 'exit' to quit.\n")
    while True:
        try:
            q = input("You> ")
        except (EOFError, KeyboardInterrupt):
            break
        if q.strip().lower() in {"exit", "quit", "q"}:
            break
        show(q)


if __name__ == "__main__":
    main()
