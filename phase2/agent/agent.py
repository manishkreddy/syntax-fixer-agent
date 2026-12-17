"""The agent: perceive (extract facts) -> reason (KB + inference) -> act (fix).

Everything runs locally.  The only check that is not done by our own rules is
the final verification, which uses Python's built-in compile() (part of the
interpreter, not an API) to confirm the repaired file now parses.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .fact_extractor import CLOSER_CHAR, Extraction, extract
from .inference import Result, ask
from .logic import KnowledgeBase, Term, parse_kb, parse_query, substitute, unify
from .proof_tree import Node

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_KB = os.path.join(os.path.dirname(HERE), "knowledge_base.pl")


def load_kb_text(path: str = DEFAULT_KB) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


# --------------------------------------------------------------------------
# Saturation: every fact the rules can derive (used by the fixer)
# --------------------------------------------------------------------------
def saturate(kb: KnowledgeBase) -> List[Term]:
    """Forward-chain to a fixpoint and return every known fact.

    Facts are indexed by (predicate, first argument) so joins such as
    next_code_line(L, M) stay fast on files with thousands of lines.
    """
    known = set()
    by_pred: Dict[str, List[Term]] = {}
    by_first: Dict[Tuple[str, Term], List[Term]] = {}

    def add(t: Term) -> bool:
        if t in known:
            return False
        known.add(t)
        by_pred.setdefault(t.functor, []).append(t)
        if t.args:
            by_first.setdefault((t.functor, t.args[0]), []).append(t)
        return True

    for f in kb.facts:
        add(f.head)

    def match(body, theta):
        if not body:
            yield theta
            return
        goal = body[0]
        first = substitute(goal.args[0], theta) if goal.args else None
        pool = by_first.get((goal.functor, first), []) if isinstance(first, Term) else by_pred.get(goal.functor, [])
        for fact in list(pool):
            th = unify(goal, fact, theta)
            if th is not None:
                yield from match(body[1:], th)

    changed = True
    while changed:
        changed = False
        for r in kb.rules:
            for th in list(match(r.body, {})):
                if add(substitute(r.head, th)):
                    changed = True
    return sorted(known, key=str)


# --------------------------------------------------------------------------
# Natural language -> logic query (simple offline templates, no NLP API)
# --------------------------------------------------------------------------
_NL = [
    (r"(what|which)('s| is)? (is )?(wrong|the (syntax )?error|the problem) (with|on|in|at) line (\d+)", "syntax_error(l{0}, E)"),
    (r"(error|problem|issue) (on|at|in) line (\d+)", "syntax_error(l{0}, E)"),
    (r"how (do|can|should) (i|we|you) (fix|correct|repair) line (\d+)", "fix(l{0}, A)"),
    (r"(fix|correct|repair) (for )?line (\d+)", "fix(l{0}, A)"),
    (r"is line (\d+) missing a colon", "missing_colon(l{0})"),
    (r"(does )?line (\d+) (have|has) an? unclosed (bracket|paren\w*)", "unclosed_bracket(l{0}, B)"),
    (r"is line (\d+) (a )?(compound|block) header", "compound_header(l{0})"),
    (r"(which|what) lines? (have|has|contain) (errors|syntax errors)", "syntax_error(L, E)"),
    (r"(does|is) (the |this )?file (have (any )?errors|broken|need repair)", "needs_repair(F)"),
]


def nl_to_query(text: str) -> str:
    t = text.lower().strip()
    if re.match(r"^[a-z_]+\(.*\)\s*[.?]?$", text.strip()):
        return text.strip()          # already a logic query
    for pat, tmpl in _NL:
        m = re.search(pat, t)
        if m:
            nums = [g for g in m.groups() if g and g.isdigit()]
            return tmpl.format(*nums)
    raise ValueError("Sorry, I only understand questions like 'what is wrong with line 3', "
                     "'how do I fix line 3', 'is line 3 missing a colon', 'which lines have errors', "
                     "or a logic query such as fix(l3, A).")


# --------------------------------------------------------------------------
# Explanations ("why?") produced from the backward-chaining proof tree
# --------------------------------------------------------------------------
_PHRASE = {
    "starts_with": "line {0} starts with the word '{1}'",
    "block_keyword": "'{0}' is a block keyword",
    "conditional_keyword": "'{0}' introduces a condition",
    "compound_header": "line {0} is a compound-statement header",
    "conditional_header": "line {0} is a condition header",
    "lacks_colon": "line {0} has no ':' at the top level",
    "missing_colon": "line {0} is missing its ':'",
    "unmatched_open": "a {1} opened on line {0} is never closed",
    "unclosed_bracket": "line {0} has an unclosed {1}",
    "closer": "a {0} is closed with {1}",
    "unterminated_string": "a {1}-quoted string on line {0} is not terminated",
    "quote_char": "a {0}-quoted string ends with {1}",
    "unclosed_string": "line {0} has an unclosed string (needs {1})",
    "single_equals": "line {0} contains a single '='",
    "assign_in_condition": "line {0} assigns inside a condition",
    "followed_by_operand": "the first word of line {0} is directly followed by a value",
    "old_print": "line {0} uses the Python 2 print statement",
    "misspelling": "'{0}' is a common misspelling of '{1}'",
    "misspelt_keyword": "line {0} misspells '{2}' as '{1}'",
    "empty_body": "line {0} has nothing after its header",
    "next_code_line": "line {1} is the statement after line {0}",
    "not_indented_after": "line {1} is not indented more than line {0}",
    "indented_more": "line {0} is indented more than line {1}",
    "plain_statement": "line {0} is a simple statement, not a block header",
    "missing_indent": "line {0} should be indented",
    "unexpected_indent": "line {0} is indented although no block was opened",
    "mismatched_close": "on line {0} '{1}' closes a {2}",
    "wrong_closer": "line {0} uses {1} where {2} is needed",
    "unexpected_close": "line {0} has a closing {1} with no opener",
    "extra_closer": "line {0} has an extra {1}",
    "syntax_error": "line {0} has the error {1}",
    "fix": "line {0} is fixed by {1}",
    "in_file": "line {0} belongs to file {1}",
    "has_error": "file {0} has at least one syntax error",
    "needs_repair": "file {0} needs repair",
}


def _phrase(t: Term) -> str:
    args = [str(a).strip("'\"") if str(a).startswith(("'", '"')) and len(str(a)) > 3 else str(a) for a in t.args]
    args = [a[1:] if re.fullmatch(r"l\d+", a) else a for a in args]
    tpl = _PHRASE.get(t.functor)
    return tpl.format(*args) if tpl else str(t)


def explain(tree: Node) -> str:
    """Turn a backward proof tree into a 'because ...' paragraph."""
    lines: List[str] = []

    def go(n: Node, depth: int) -> None:
        try:
            term = parse_query(n.text)[0]
            txt = _phrase(term)
        except Exception:
            txt = n.text
        how = "(observed in the code / known fact)" if n.status == "fact" else f"(by rule {n.note.split(':')[0]})"
        lines.append("  " * depth + f"- {txt} {how}")
        for c in n.children:
            go(c, depth + 1)

    go(tree, 0)
    return "\n".join(lines)


# --------------------------------------------------------------------------
# The agent
# --------------------------------------------------------------------------
@dataclass
class FileReport:
    path: str
    compiled_before: bool
    compiled_after: bool
    errors: List[str] = field(default_factory=list)
    fixes: List[str] = field(default_factory=list)
    rounds: int = 0
    fixed_source: str = ""
    compiler_message: str = ""


def _compiles(src: str) -> Tuple[bool, str]:
    try:
        compile(src, "<agent-check>", "exec")
        return True, ""
    except SyntaxError as e:          # includes IndentationError / TabError
        return False, f"{e.__class__.__name__}: {e.msg} (line {e.lineno})"
    except ValueError as e:
        return False, str(e)


class SyntaxAgent:
    def __init__(self, kb_path: str = DEFAULT_KB):
        self.kb_text = load_kb_text(kb_path)
        parse_kb(self.kb_text)          # validate early

    # ---------------- reasoning ----------------
    def kb_for(self, src: str, filename: str = "file.py") -> Tuple[KnowledgeBase, Extraction]:
        ex = extract(src, filename)
        return KnowledgeBase.from_texts(self.kb_text, ex.fact_text()), ex

    def query(self, src: str, question: str, method: str = "backward", filename: str = "file.py") -> Result:
        kb, _ = self.kb_for(src, filename)
        return ask(kb, parse_query(nl_to_query(question)), method)

    def diagnose(self, src: str, filename: str = "file.py") -> Tuple[List[Term], List[Term]]:
        kb, _ = self.kb_for(src, filename)
        derived = saturate(kb)
        errs = [t for t in derived if t.functor == "syntax_error"]
        fixes = [t for t in derived if t.functor == "fix"]
        key = lambda t: (int(str(t.args[0])[1:]), str(t))
        return sorted(errs, key=key), sorted(fixes, key=key)

    # ---------------- acting ----------------
    @staticmethod
    def _apply(lines: List[str], ex: Extraction, fixes: List[Term]) -> List[str]:
        out = list(lines)
        prio = {"'\"'": 0, "\"'\"": 0, "')'": 1, "']'": 1, "'}'": 1, "':'": 2}
        by_line: Dict[int, List[Term]] = {}
        for f in fixes:
            by_line.setdefault(int(str(f.args[0])[1:]), []).append(f)
        for ln, fs in by_line.items():
            info = ex.lines[ln]
            idx = ln - 1
            appends = sorted([f for f in fs if f.args[1].functor == "append"],
                             key=lambda f: prio.get(str(f.args[1].args[0]), 1))
            others = [f for f in fs if f.args[1].functor != "append"]
            for f in others:
                act = f.args[1]
                text = out[idx]
                if act.functor == "replace":
                    old, new = (str(a).strip("'\"") if str(a)[0] in "'\"" else str(a) for a in act.args)
                    if old == "=":
                        m = re.search(r"(?<![=!<>:+\-*/%&|^@])=(?!=)", info.code)
                        if m:
                            text = text[:m.start()] + "==" + text[m.end():]
                    elif info.mismatch and old in ")]}":
                        col = next(c for c, ch, _ in info.mismatch if ch == old)
                        text = text[:col] + new + text[col + 1:]
                    else:
                        text = re.sub(r"^(\s*)" + re.escape(old) + r"\b", r"\g<1>" + new, text, count=1)
                elif act.functor == "wrap_in_parentheses":
                    m = re.match(r"^(\s*)print\s+(.*?)(\s*)(#.*)?$", text)
                    if m:
                        text = f"{m.group(1)}print({m.group(2).rstrip()}){' ' + m.group(4) if m.group(4) else ''}"
                elif act.functor == "delete":
                    col = info.extra[0][0]
                    text = text[:col] + text[col + 1:]
                elif act.functor == "indent":
                    prev = max(k for k in ex.lines if k < ln and ex.lines[k].is_start)
                    text = " " * (ex.lines[prev].indent + 4) + text.lstrip()
                elif act.functor == "dedent":
                    prev = max(k for k in ex.lines if k < ln and ex.lines[k].is_start)
                    text = " " * ex.lines[prev].indent + text.lstrip()
                out[idx] = text
            for f in appends:
                ch = str(f.args[1].args[0])[1:-1]
                tgt = (info.end_line or ln) if ch == ":" else ln
                tinfo = ex.lines[tgt]
                text = out[tgt - 1]
                cut = tinfo.code_end + (len(text) - len(lines[tgt - 1]))
                out[tgt - 1] = text[:cut] + ch + text[cut:]
        return out

    def repair(self, src: str, filename: str = "file.py", max_rounds: int = 6) -> FileReport:
        ok_before, msg = _compiles(src)
        rep = FileReport(filename, ok_before, ok_before, compiler_message=msg)
        current = src
        if ok_before:
            # Safety guard: code that Python already accepts is never modified.
            rep.fixed_source = src
            return rep
        seen_fixes = set()
        for rnd in range(1, max_rounds + 1):
            errs, fixes = self.diagnose(current, filename)
            new = [f for f in fixes if (str(f), current) not in seen_fixes]
            if not new:
                break
            rep.rounds = rnd
            rep.errors += [f"round {rnd}: {e}" for e in errs]
            rep.fixes += [f"round {rnd}: {f}" for f in new]
            for f in new:
                seen_fixes.add((str(f), current))
            _, ex = self.kb_for(current, filename)
            current = "\n".join(self._apply(current.split("\n"), ex, new))
        rep.fixed_source = current
        rep.compiled_after, after_msg = _compiles(current)
        if not rep.compiled_after:
            rep.compiler_message = after_msg
        return rep
