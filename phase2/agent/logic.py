"""First-order logic core: terms, unification, substitutions and a KB parser.

No third-party libraries and no external APIs: everything here is plain Python.

Syntax of the knowledge base (Prolog-like Horn clauses):

    % comment
    block_keyword(def).                              <- fact
    missing_colon(L) :- compound_header(L),          <- rule
                        ends_without_colon(L).

Variables start with an upper-case letter or '_'.  Constants start with a
lower-case letter, are numbers, or are quoted strings ('...' or "...").
Compound terms such as append(':') are allowed as arguments.
"""
from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple, Union


# --------------------------------------------------------------------------
# Terms
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Var:
    name: str

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class Term:
    """A constant (no args) or a compound term / atom f(t1..tn)."""
    functor: str
    args: Tuple["Expr", ...] = ()

    def __str__(self) -> str:
        if not self.args:
            return self.functor
        return f"{self.functor}({', '.join(str(a) for a in self.args)})"


Expr = Union[Var, Term]
Subst = Dict[Var, Expr]


@dataclass
class Clause:
    """A definite (Horn) clause  head :- body1, ..., bodyN.  Facts have no body."""
    head: Term
    body: List[Term] = field(default_factory=list)
    label: str = ""  # e.g. "R3" - used when drawing trees

    def is_fact(self) -> bool:
        return not self.body

    def __str__(self) -> str:
        if self.is_fact():
            return f"{self.head}."
        return f"{self.head} :- {', '.join(str(b) for b in self.body)}."

    def as_fol(self) -> str:
        """Human readable implication form: b1 ∧ b2 ⇒ head."""
        if self.is_fact():
            return str(self.head)
        return f"{' ∧ '.join(str(b) for b in self.body)} ⇒ {self.head}"

    def as_cnf(self) -> str:
        """Disjunctive (clausal) form used by resolution: ¬b1 ∨ ¬b2 ∨ head."""
        lits = [f"¬{b}" for b in self.body] + [str(self.head)]
        return " ∨ ".join(lits)


# --------------------------------------------------------------------------
# Substitution helpers
# --------------------------------------------------------------------------
def walk(x: Expr, theta: Subst) -> Expr:
    while isinstance(x, Var) and x in theta:
        x = theta[x]
    return x


def substitute(x: Expr, theta: Subst) -> Expr:
    x = walk(x, theta)
    if isinstance(x, Term) and x.args:
        return Term(x.functor, tuple(substitute(a, theta) for a in x.args))
    return x


def occurs(v: Var, x: Expr, theta: Subst) -> bool:
    x = walk(x, theta)
    if x == v:
        return True
    if isinstance(x, Term):
        return any(occurs(v, a, theta) for a in x.args)
    return False


def unify(x: Expr, y: Expr, theta: Optional[Subst]) -> Optional[Subst]:
    """Robinson unification with occurs check. Returns an extended copy or None."""
    if theta is None:
        return None
    x, y = walk(x, theta), walk(y, theta)
    if x == y:
        return theta
    if isinstance(x, Var):
        if occurs(x, y, theta):
            return None
        new = dict(theta)
        new[x] = y
        return new
    if isinstance(y, Var):
        return unify(y, x, theta)
    if x.functor != y.functor or len(x.args) != len(y.args):
        return None
    for a, b in zip(x.args, y.args):
        theta = unify(a, b, theta)
        if theta is None:
            return None
    return theta


def variables(x: Expr) -> List[Var]:
    out: List[Var] = []

    def go(t: Expr) -> None:
        if isinstance(t, Var):
            if t not in out:
                out.append(t)
        else:
            for a in t.args:
                go(a)

    go(x)
    return out


def is_ground(x: Expr) -> bool:
    return not variables(x)


_counter = itertools.count(1)


def standardize_apart(c: Clause) -> Clause:
    """Rename the variables of a clause so they are fresh (L -> L_7)."""
    n = next(_counter)
    mapping: Subst = {}
    for t in [c.head, *c.body]:
        for v in variables(t):
            if v not in mapping:
                mapping[v] = Var(f"{v.name}_{n}")
    return Clause(substitute(c.head, mapping), [substitute(b, mapping) for b in c.body], c.label)


def format_subst(theta: Subst, only: Optional[Iterable[Var]] = None) -> str:
    """Render {L/l2, X/append(':')} restricted to `only` vars if given."""
    keys = list(only) if only is not None else list(theta.keys())
    parts = []
    for v in keys:
        if v in theta:
            parts.append(f"{v}/{substitute(v, theta)}")
    return "{" + ", ".join(parts) + "}"


# --------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------
_TOKEN = re.compile(
    r"""\s*(?:
        (?P<comment>%[^\n]*)
      | (?P<neck>:-)
      | (?P<str>'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")
      | (?P<num>-?\d+)
      | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
      | (?P<punct>[(),.?])
    )""",
    re.VERBOSE,
)


def _tokenize(text: str) -> List[str]:
    tokens, pos = [], 0
    text = text.rstrip()
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            if text[pos:].strip() == "":
                break
            raise SyntaxError(f"KB parse error near: {text[pos:pos + 30]!r}")
        pos = m.end()
        if m.lastgroup == "comment":
            continue
        tokens.append(m.group(m.lastgroup))
    return tokens


class _Parser:
    def __init__(self, tokens: List[str]):
        self.toks, self.i = tokens, 0

    def peek(self) -> Optional[str]:
        return self.toks[self.i] if self.i < len(self.toks) else None

    def take(self, expected: Optional[str] = None) -> str:
        tok = self.peek()
        if tok is None or (expected is not None and tok != expected):
            raise SyntaxError(f"KB parse error: expected {expected!r}, got {tok!r}")
        self.i += 1
        return tok

    def term(self) -> Expr:
        tok = self.take()
        if tok[0] in "'\"":
            return Term(tok)  # quoted constant keeps its quotes for display
        if tok[0].isupper() or tok[0] == "_":
            return Var(tok)
        if self.peek() == "(":
            self.take("(")
            args = [self.term()]
            while self.peek() == ",":
                self.take(",")
                args.append(self.term())
            self.take(")")
            return Term(tok, tuple(args))
        return Term(tok)

    def atom(self) -> Term:
        t = self.term()
        if not isinstance(t, Term):
            raise SyntaxError("a variable cannot be used as a predicate")
        return t

    def clause(self) -> Clause:
        head = self.atom()
        body: List[Term] = []
        if self.peek() == ":-":
            self.take(":-")
            body.append(self.atom())
            while self.peek() == ",":
                self.take(",")
                body.append(self.atom())
        self.take(".")
        return Clause(head, body)


def parse_kb(text: str) -> List[Clause]:
    p = _Parser(_tokenize(text))
    clauses = []
    while p.peek() is not None:
        clauses.append(p.clause())
    return clauses


def parse_query(text: str) -> List[Term]:
    """Parse 'a(X), b(X)' (optionally ending with '.' or '?') into goals."""
    text = text.strip().rstrip("?").rstrip(".")
    p = _Parser(_tokenize(text))
    goals = [p.atom()]
    while p.peek() == ",":
        p.take(",")
        goals.append(p.atom())
    if p.peek() is not None:
        raise SyntaxError(f"unexpected {p.peek()!r} in query")
    return goals


# --------------------------------------------------------------------------
# Knowledge base container
# --------------------------------------------------------------------------
class KnowledgeBase:
    def __init__(self, rules: List[Clause], facts: List[Clause]):
        self.rules = rules
        self.facts = facts
        for i, r in enumerate(self.rules, 1):
            r.label = r.label or f"R{i}"
        for i, f in enumerate(self.facts, 1):
            f.label = f.label or f"F{i}"

    @classmethod
    def from_texts(cls, kb_text: str, fact_text: str = "") -> "KnowledgeBase":
        static = parse_kb(kb_text)
        rules = [c for c in static if not c.is_fact()]
        facts = [c for c in static if c.is_fact()] + parse_kb(fact_text)
        return cls(rules, facts)

    @property
    def clauses(self) -> List[Clause]:
        return self.facts + self.rules

    def fact_index(self) -> Dict[str, List[Clause]]:
        idx: Dict[str, List[Clause]] = {}
        for f in self.facts:
            idx.setdefault(f.head.functor, []).append(f)
        return idx
