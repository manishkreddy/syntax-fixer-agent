#!/usr/bin/env python3
"""Command line interface of the offline Syntax-Correcting AI Agent (Phase 2).

Examples
  python main.py demo
  python main.py fix examples/buggy_calc.py            # show diagnosis + repaired code
  python main.py fix examples/buggy_calc.py --write    # overwrite the file
  python main.py ask examples/buggy_calc.py "what is wrong with line 5" --method all --why
  python main.py ask examples/buggy_calc.py "missing_colon(l4)" --method resolution
  python main.py facts examples/buggy_calc.py
  python main.py scan https://github.com/<user>/<repo> --out fixed_repo
  python main.py chat examples/buggy_calc.py           # interactive question loop
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agent import SyntaxAgent, explain, nl_to_query          # noqa: E402
from agent.inference import ask                               # noqa: E402
from agent.logic import parse_query                           # noqa: E402
from agent.proof_tree import render_ascii                     # noqa: E402
from agent import repo_scanner                                # noqa: E402

METHODS = ["forward", "backward", "resolution"]


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def show_numbered(src):
    for i, line in enumerate(src.split("\n"), 1):
        print(f"{i:3} | {line}")


def cmd_fix(a, agent):
    src = read(a.file)
    errs, fixes = agent.diagnose(src, a.file)
    print("Source:"); show_numbered(src)
    print("\nErrors found (derived by the knowledge base):")
    for e in errs or ["none"]:
        print("  ", e)
    rep = agent.repair(src, a.file)
    print("\nFixes applied:")
    for f in rep.fixes or ["none"]:
        print("  ", f)
    print("\nRepaired code:"); show_numbered(rep.fixed_source)
    print(f"\nCompiles before: {rep.compiled_before}   Compiles after: {rep.compiled_after}"
          + (f"   ({rep.compiler_message})" if not rep.compiled_after else ""))
    if a.write and rep.fixes:
        with open(a.file, "w", encoding="utf-8") as fh:
            fh.write(rep.fixed_source)
        print(f"Wrote {a.file}")


def answer(agent, src, question, method, why, filename):
    q = nl_to_query(question)
    kb, _ = agent.kb_for(src, filename)
    methods = METHODS if method == "all" else [method]
    print(f"Question : {question}\nLogic    : {q}")
    for m in methods:
        res = ask(kb, parse_query(q), m)
        print(f"\n=== {m.upper()} ({res.elapsed_ms:.2f} ms) -> {res.answer_text()}")
        print(render_ascii(res.tree))
    if why:
        res = ask(kb, parse_query(q), "backward")
        print("\nWhy?")
        print(explain(res.tree) if res.answer else "No rule in the knowledge base supports this, so the answer is NO.")


def cmd_ask(a, agent):
    answer(agent, read(a.file), a.question, a.method, a.why, a.file)


def cmd_chat(a, agent):
    src = read(a.file)
    show_numbered(src)
    print("\nAsk a question (empty line to quit), e.g. 'how do I fix line 1'")
    while True:
        try:
            q = input("\n> ").strip()
        except EOFError:
            break
        if not q:
            break
        try:
            answer(agent, src, q, a.method, True, a.file)
        except Exception as e:          # keep the loop alive on bad input
            print("!", e)


def cmd_facts(a, agent):
    kb, ex = agent.kb_for(read(a.file), a.file)
    print(ex.fact_text())


def cmd_scan(a, agent):
    reports = repo_scanner.scan(a.target, a.out, a.in_place, agent)
    print(repo_scanner.summary(reports))
    for r in reports:
        if r.fixes:
            print(f"\n{r.path}")
            for f in r.fixes:
                print("   ", f)


def cmd_demo(a, agent):
    here = os.path.dirname(os.path.abspath(__file__))
    a.file = os.path.join(here, "examples", "buggy_calc.py")
    a.write = False
    cmd_fix(a, agent)
    print("\n" + "=" * 70)
    answer(agent, read(a.file), "how do I fix line 6", "all", True, a.file)


def main(argv=None):
    p = argparse.ArgumentParser(description="Offline AI agent that corrects Python syntax errors (no APIs).")
    p.add_argument("--kb", default=None, help="knowledge base file (default: knowledge_base.pl)")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("fix"); s.add_argument("file"); s.add_argument("--write", action="store_true")
    s = sub.add_parser("ask"); s.add_argument("file"); s.add_argument("question")
    s.add_argument("--method", choices=METHODS + ["all"], default="all"); s.add_argument("--why", action="store_true")
    s = sub.add_parser("chat"); s.add_argument("file"); s.add_argument("--method", choices=METHODS + ["all"], default="backward")
    s = sub.add_parser("facts"); s.add_argument("file")
    s = sub.add_parser("scan"); s.add_argument("target", help="GitHub URL or local folder")
    s.add_argument("--out", default="", help="write repaired files here"); s.add_argument("--in-place", action="store_true")
    sub.add_parser("demo")
    a = p.parse_args(argv)
    agent = SyntaxAgent(a.kb) if a.kb else SyntaxAgent()
    {"fix": cmd_fix, "ask": cmd_ask, "chat": cmd_chat, "facts": cmd_facts,
     "scan": cmd_scan, "demo": cmd_demo}[a.cmd](a, agent)


if __name__ == "__main__":
    main()
