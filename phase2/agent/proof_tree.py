"""A tiny tree structure used by all three inference methods, with ASCII output.

SVG rendering for the report lives in report/svg_tree.py; this module only
holds the data and a terminal-friendly printer.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass
class Node:
    text: str                       # main label, e.g. "missing_colon(l2)"
    note: str = ""                  # rule / substitution annotation
    status: str = "ok"              # ok | fact | fail | empty | goal
    children: List["Node"] = field(default_factory=list)

    def add(self, child: "Node") -> "Node":
        self.children.append(child)
        return child

    def to_dict(self) -> dict:
        return {"text": self.text, "note": self.note, "status": self.status,
                "children": [c.to_dict() for c in self.children]}


_MARK = {"ok": "", "fact": "  [fact]", "fail": "  ✗", "empty": "  ■", "goal": ""}


def render_ascii(root: Node) -> str:
    lines: List[str] = []

    def go(n: Node, prefix: str, last: bool, top: bool) -> None:
        conn = "" if top else ("└── " if last else "├── ")
        note = f"   ⟨{n.note}⟩" if n.note else ""
        lines.append(f"{prefix}{conn}{n.text}{_MARK.get(n.status, '')}{note}")
        child_prefix = prefix if top else prefix + ("    " if last else "│   ")
        for i, c in enumerate(n.children):
            go(c, child_prefix, i == len(n.children) - 1, False)

    go(root, "", True, True)
    return "\n".join(lines)
