"""Scan a GitHub repository (or a local folder) and repair every .py file.

A GitHub URL is fetched with a plain `git clone` (the git protocol), not
with the GitHub REST API or any other web API.  All analysis is local.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from typing import List, Tuple

from .agent import FileReport, SyntaxAgent

SKIP_DIRS = {".git", "venv", ".venv", "env", "__pycache__", "node_modules", "site-packages", ".tox"}


def fetch(target: str) -> Tuple[str, bool]:
    """Return (local_path, is_temporary)."""
    if os.path.isdir(target):
        return os.path.abspath(target), False
    if target.startswith(("http://", "https://", "git@")) or target.endswith(".git"):
        tmp = tempfile.mkdtemp(prefix="syntax-agent-")
        subprocess.run(["git", "clone", "--depth", "1", "--quiet", target, tmp], check=True)
        return tmp, True
    raise FileNotFoundError(f"{target} is neither a folder nor a git URL")


def python_files(root: str) -> List[str]:
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        out += [os.path.join(d, f) for f in sorted(files) if f.endswith(".py")]
    return out


def scan(target: str, out_dir: str = "", in_place: bool = False, agent: SyntaxAgent = None) -> List[FileReport]:
    agent = agent or SyntaxAgent()
    root, temp = fetch(target)
    reports: List[FileReport] = []
    try:
        for path in python_files(root):
            rel = os.path.relpath(path, root)
            with open(path, encoding="utf-8", errors="replace") as fh:
                src = fh.read()
            rep = agent.repair(src, rel)
            reports.append(rep)
            if rep.fixes and (out_dir or in_place):
                dest = path if in_place else os.path.join(out_dir, rel)
                os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
                with open(dest, "w", encoding="utf-8") as fh:
                    fh.write(rep.fixed_source)
    finally:
        if temp:
            shutil.rmtree(root, ignore_errors=True)
    return reports


def summary(reports: List[FileReport]) -> str:
    lines = ["| File | Compiled before | Fixes applied | Compiles after |", "|---|---|---|---|"]
    for r in reports:
        lines.append(f"| {r.path} | {'yes' if r.compiled_before else 'NO'} | {len(r.fixes)} | "
                     f"{'yes' if r.compiled_after else 'NO - ' + r.compiler_message} |")
    broken = [r for r in reports if not r.compiled_before]
    repaired = [r for r in broken if r.compiled_after]
    lines.append("")
    lines.append(f"{len(reports)} Python files scanned, {len(broken)} had syntax errors, "
                 f"{len(repaired)} of them now compile.")
    return "\n".join(lines)
