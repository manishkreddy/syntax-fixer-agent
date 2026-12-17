#!/usr/bin/env python3
"""Run the 10 evaluation queries through the Phase 2 agent.

Writes evaluation/results.json, which report/generate_report.py turns into the
"10 queries" table.  Put your Phase 1 bot's answers in queries.json ("phase1")
and re-run this script and the report generator.
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from agent import SyntaxAgent, nl_to_query  # noqa: E402

EXPECTED = {  # what a correct Phase 2 answer must contain (used to mark it right/wrong)
    1: "missing_colon", 2: "replace('=', '==')", 3: "unclosed_bracket(paren)", 4: "append('\"')",
    5: "python2_print", 6: "replace(whlie, while)", 7: "missing_indentation", 8: "unexpected_indentation",
    9: "replace(')', ']')", 10: "missing_comma",
}



def main():
    agent = SyntaxAgent()
    with open(os.path.join(HERE, "queries.json"), encoding="utf-8") as fh:
        queries = json.load(fh)
    out = []
    for q in queries:
        t0 = time.perf_counter()
        logic = nl_to_query(q["question"])
        res = agent.query(q["code"], q["question"], "backward")
        rep = agent.repair(q["code"])
        ms = (time.perf_counter() - t0) * 1000
        ans = res.answer_text()
        ok = res.answer and EXPECTED[q["id"]] in ans
        out.append({**q, "logic": logic, "phase2": ans, "phase2_correct": ok,
                    "fixed_code": rep.fixed_source, "compiles_after": rep.compiled_after,
                    "time_ms": round(ms, 2)})
        print(f"{q['id']:2}. {q['question']:<28} {logic:<24} {ans:<45} {'OK' if ok else 'WRONG'} "
              f"compiles_after={rep.compiled_after} {ms:.1f} ms")
    with open(os.path.join(HERE, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    print(f"\nPhase 2 correct: {sum(r['phase2_correct'] for r in out)}/{len(out)}")


if __name__ == "__main__":
    main()
