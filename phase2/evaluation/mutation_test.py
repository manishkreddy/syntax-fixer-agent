#!/usr/bin/env python3
"""Robustness test on real code: inject ONE known syntax error into valid
Python files and check whether the agent restores the original exactly.

usage: python evaluation/mutation_test.py <folder-or-git-url> [...] [--per-type 40]
"""
import os
import random
import re
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from agent import SyntaxAgent                   # noqa: E402
from agent.repo_scanner import fetch, python_files  # noqa: E402

MUTATIONS = {
    "remove header colon": (r"^(\s*(?:def|if|for|while|class|elif)\b.*):(\s*)$", lambda m: m.group(1) + m.group(2)),
    "== becomes = in if": (r"^(\s*if [^=()\[\]{}]*?) == ([^=]*:\s*)$", lambda m: m.group(1) + " = " + m.group(2)),
    "drop closing paren": (r"^(\s*\w[\w.]*\([^()\n#\"']*)\)(\s*)$", lambda m: m.group(1) + m.group(2)),
    "misspell return": (r"^(\s*)return (\S)", lambda m: m.group(1) + "retrun " + m.group(2)),
    "dedent block body": (r"PLACEHOLDER", None),
}


def mutate(src, kind, rng):
    lines = src.split("\n")
    if kind == "dedent block body":
        cands = [i for i in range(len(lines) - 1)
                 if re.match(r"^(\s*)(if|for|while) .*:\s*$", lines[i])
                 and re.match(r"^\s+\S", lines[i + 1]) and i + 2 < len(lines)
                 and len(lines[i + 1]) - len(lines[i + 1].lstrip()) > len(lines[i]) - len(lines[i].lstrip())
                 and len(lines[i + 2]) - len(lines[i + 2].lstrip()) <= len(lines[i]) - len(lines[i].lstrip())
                 and lines[i + 2].strip()]
        if not cands:
            return None
        i = rng.choice(cands)
        lines[i + 1] = " " * (len(lines[i]) - len(lines[i].lstrip())) + lines[i + 1].lstrip()
        return "\n".join(lines)
    pat, rep = MUTATIONS[kind]
    cands = [i for i, l in enumerate(lines) if re.match(pat, l)]
    if not cands:
        return None
    i = rng.choice(cands)
    lines[i] = re.sub(pat, rep, lines[i], count=1)
    return "\n".join(lines)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    per = int(sys.argv[sys.argv.index("--per-type") + 1]) if "--per-type" in sys.argv else 40
    args = [a for a in args if not a.isdigit()]
    rng = random.Random(7)
    agent = SyntaxAgent()
    files = []
    for t in args:
        root, _ = fetch(t)
        for p in python_files(root):
            src = open(p, errors="replace").read()
            try:
                compile(src, p, "exec")
                files.append(src)
            except Exception:
                pass
    stats = defaultdict(lambda: [0, 0, 0])   # tried, compiles, exact
    for kind in MUTATIONS:
        pool = files[:]
        rng.shuffle(pool)
        for src in pool:
            if stats[kind][0] >= per:
                break
            bad = mutate(src, kind, rng)
            if bad is None or bad == src:
                continue
            try:
                compile(bad, "m", "exec")
                continue            # mutation did not create a syntax error
            except Exception:
                pass
            rep = agent.repair(bad)
            stats[kind][0] += 1
            stats[kind][1] += rep.compiled_after
            stats[kind][2] += rep.fixed_source == src
    print(f"{'error injected':<22}{'cases':>6}{'compiles':>10}{'exact':>8}")
    tot = [0, 0, 0]
    for k, (n, c, e) in stats.items():
        print(f"{k:<22}{n:>6}{c:>10}{e:>8}")
        tot = [tot[0] + n, tot[1] + c, tot[2] + e]
    print(f"{'TOTAL':<22}{tot[0]:>6}{tot[1]:>10}{tot[2]:>8}   "
          f"({100 * tot[1] / max(tot[0], 1):.1f}% compile, {100 * tot[2] / max(tot[0], 1):.1f}% exact)")


if __name__ == "__main__":
    main()
