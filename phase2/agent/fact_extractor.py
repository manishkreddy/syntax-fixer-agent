"""Turn Python source text into ground facts for the knowledge base.

This is the agent's *perception*: it only reports what it sees in the text
(which word starts a line, whether the line has a top-level ':', which
brackets are left open, ...).  It never decides what is an error.  That is
the job of the rules in knowledge_base.pl.

A hand-written scanner is used instead of Python's `ast`/`tokenize`, because
those stop at the first syntax error, while the agent must keep going and
report every problem in the file.

Lines are named l1, l2, ... (1-based physical line numbers).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

BLOCK_KEYWORDS = {"def", "class", "if", "elif", "else", "for", "while", "try",
                  "except", "finally", "with", "async"}
OPEN = {"(": "paren", "[": "bracket", "{": "brace"}
CLOSE = {")": "paren", "]": "bracket", "}": "brace"}
CLOSER_CHAR = {"paren": ")", "bracket": "]", "brace": "}"}
_WORD = re.compile(r"[a-z][a-z0-9_]*")
_STMT_START = re.compile(r"(def|class|if|elif|else|for|while|return|import|from|print|try|except|finally|with|raise|pass|break|continue|del|assert)\b|[A-Za-z_][\w.]*\s*(=(?!=)|\+=|-=|\*=|/=)")
_ANYWORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_SINGLE_EQ = re.compile(r"(?<![=!<>:+\-*/%&|^@])=(?!=)")


@dataclass
class LineInfo:
    no: int
    text: str
    indent: int = 0
    code: str = ""                    # code with strings blanked and comment removed
    code_end: int = 0                 # column where code (before comment) ends
    is_start: bool = False            # first physical line of a statement
    end_line: int = 0                 # last physical line of this statement
    open_cols: List[Tuple[int, str]] = field(default_factory=list)
    mismatch: List[Tuple[int, str, str]] = field(default_factory=list)   # col, found, expected kind
    extra: List[Tuple[int, str]] = field(default_factory=list)            # col, char
    unterminated: Optional[str] = None                                     # 'double' | 'single'


@dataclass
class Extraction:
    file_const: str
    lines: Dict[int, LineInfo]
    facts: List[str]

    def fact_text(self) -> str:
        return "\n".join(f + "." for f in self.facts)


def _file_const(name: str) -> str:
    base = re.sub(r"[^a-z0-9_]", "_", name.lower().rsplit("/", 1)[-1])
    return base if base and base[0].isalpha() else "f_" + base


def _scan(src: str, heuristic: bool = True) -> Dict[int, LineInfo]:
    """Character scanner: strings, comments, brackets, statement boundaries."""
    raw = src.split("\n")
    infos: Dict[int, LineInfo] = {}
    stack: List[Tuple[str, int, int]] = []   # kind, line, col
    triple: Optional[str] = None             # open triple quote delimiter
    continued = False                        # previous line ended with '\'
    for i, text in enumerate(raw, 1):
        info = LineInfo(i, text)
        expanded = text.expandtabs(8)
        info.indent = len(expanded) - len(expanded.lstrip(" "))
        info.is_start = not stack and triple is None and not continued and text.strip() != ""
        code = []
        j, n = 0, len(text)
        quote: Optional[str] = None
        info.code_end = len(text.rstrip())
        while j < n:
            ch = text[j]
            if triple is not None:
                if text.startswith(triple, j):
                    code.append(" " * 3)
                    j += 3
                    triple = None
                    continue
                code.append(" ")
                j += 1
                continue
            if quote is not None:
                if ch == "\\":
                    code.append("  ")
                    j += 2
                    continue
                code.append(" " if ch != quote else ch)
                if ch == quote:
                    quote = None
                j += 1
                continue
            if ch == "#":
                info.code_end = len(text[:j].rstrip())
                break
            if text.startswith('"""', j) or text.startswith("'''", j):
                triple = text[j:j + 3]
                code.append(text[j:j + 3])
                j += 3
                continue
            if ch in "\"'":
                quote = ch
                code.append(ch)
                j += 1
                continue
            if ch in OPEN:
                stack.append((OPEN[ch], i, j))
            elif ch in CLOSE:
                if not stack:
                    info.extra.append((j, ch))
                elif stack[-1][0] != CLOSE[ch]:
                    kind, ln, col = stack.pop()
                    info.mismatch.append((j, ch, kind))
                else:
                    stack.pop()
            code.append(ch)
            j += 1
        if quote is not None:              # string not closed on this line
            info.unterminated = "double" if quote == '"' else "single"
            info.code_end = len(text.rstrip())
        info.code = "".join(code)
        continued = info.code.rstrip().endswith("\\")
        infos[i] = info
        # Heuristic: a bracket left open is "unclosed" if the next non-blank
        # line clearly starts a new statement (same/less indent and the
        # current line does not end with a continuation character).
        if heuristic and stack and quote is None and triple is None:
            nxt = next((raw[k] for k in range(i, len(raw)) if raw[k].strip()), None)
            ends = info.code.rstrip()[-1:] if info.code.strip() else ""
            if nxt is not None:
                nxt_exp = nxt.expandtabs(8)
                nxt_indent = len(nxt_exp) - len(nxt_exp.lstrip(" "))
                opener_line = stack[0][1]
                opener_indent = infos[opener_line].indent
                nxt_s = nxt.strip()
                starts_stmt = bool(_STMT_START.match(nxt_s))
                cont = ends in {",", "(", "[", "{", "+", "-", "*", "/", "\\", "=", ".", ":", "|", "&", "%"}
                if starts_stmt and nxt_indent <= opener_indent and not cont:
                    while stack:
                        kind, ln, col = stack.pop()
                        infos[ln].open_cols.append((col, kind))
            else:
                while stack:
                    kind, ln, col = stack.pop()
                    infos[ln].open_cols.append((col, kind))
    while stack:
        kind, ln, col = stack.pop()
        infos[ln].open_cols.append((col, kind))
    # statement extents
    starts = [k for k, v in infos.items() if v.is_start]
    for a, b in zip(starts, starts[1:] + [len(raw) + 1]):
        end = a
        for k in range(a, b):
            if infos[k].text.strip():
                end = k
        infos[a].end_line = end
    return infos


def _top_level_colon(code: str) -> Tuple[bool, str]:
    """Is there a ':' outside brackets?  Returns (found, text after it)."""
    depth = 0
    for k, ch in enumerate(code):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif ch == ":" and depth == 0 and not code.startswith(":=", k):
            return True, code[k + 1:]
    return False, ""


def _depth0(code: str) -> str:
    """Keep only characters outside brackets (keyword arguments are inside)."""
    out, depth = [], 0
    for ch in code:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        out.append(ch if depth == 0 and ch not in ")]}" else " ")
    return "".join(out)


def extract(src: str, filename: str = "file.py") -> Extraction:
    infos = _scan(src, heuristic=False)
    if any(i.open_cols or i.mismatch or i.extra or i.unterminated for i in infos.values()):
        infos = _scan(src, heuristic=True)   # brackets unbalanced: locate the culprit
    fc = _file_const(filename)
    facts: List[str] = []
    starts = [k for k, v in infos.items() if v.is_start]

    def L(n: int) -> str:
        return f"l{n}"

    for k in starts:
        info = infos[k]
        stmt_code = " ".join(infos[x].code for x in range(k, info.end_line + 1)).strip()
        stripped = stmt_code.lstrip()
        facts.append(f"line({L(k)})")
        facts.append(f"in_file({L(k)}, {fc})")
        m = _ANYWORD.match(stripped)
        word = m.group(0) if m else None
        if word:
            # words that would read as variables (Upper / _leading) are quoted
            const = word if _WORD.fullmatch(word) else f"'{word}'"
            facts.append(f"starts_with({L(k)}, {const})")
            after = stripped[m.end():]
            if re.match(r"[ \t]+([A-Za-z_0-9\"'{])", after) and not re.match(r"[ \t]+(and|or|in|is|not|if|else|for)\b", after) \
                    and word not in BLOCK_KEYWORDS | {"return", "import", "from", "raise", "del", "assert", "global",
                                                       "nonlocal", "yield", "lambda", "not", "await", "pass", "break",
                                                       "continue", "as", "in", "is", "and", "or"}:
                facts.append(f"followed_by_operand({L(k)})")
        found, rest = _top_level_colon(stmt_code)
        if not found:
            facts.append(f"lacks_colon({L(k)})")
        if not found or rest.strip() == "":
            facts.append(f"empty_body({L(k)})")
        soft_block = word in {"match", "case"} and found and rest.strip() == ""   # soft keywords
        if word not in BLOCK_KEYWORDS and not soft_block:
            facts.append(f"plain_statement({L(k)})")
        if word in {"if", "elif", "while"} and _SINGLE_EQ.search(_depth0(stmt_code)):
            facts.append(f"single_equals({L(k)})")

    for k, info in infos.items():
        for col, kind in info.open_cols:
            facts.append(f"unmatched_open({L(k)}, {kind})")
        for col, found, kind in info.mismatch:
            facts.append(f"mismatched_close({L(k)}, '{found}', {kind})")
        for col, ch in info.extra:
            facts.append(f"unexpected_close({L(k)}, '{ch}')")
        if info.unterminated:
            facts.append(f"unterminated_string({L(k)}, {info.unterminated})")

    for a, b in zip(starts, starts[1:]):
        facts.append(f"next_code_line({L(a)}, {L(b)})")
        if infos[b].indent <= infos[a].indent:
            facts.append(f"not_indented_after({L(a)}, {L(b)})")
        else:
            facts.append(f"indented_more({L(b)}, {L(a)})")

    # de-duplicate, keep order
    seen, uniq = set(), []
    for f in facts:
        if f not in seen:
            seen.add(f)
            uniq.append(f)
    return Extraction(fc, infos, uniq)
