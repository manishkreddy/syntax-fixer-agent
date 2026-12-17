"""The three inference engines used by the agent.

* forward_chain   - data driven: fire rules on known facts until the goal appears
* backward_chain  - goal driven: SLD search from the query down to facts
* resolution_refutation - proof by contradiction: add ¬query to the KB (in
  clausal form) and look for the empty clause □.  If □ is found the query is
  entailed (YES).  If every branch closes without □ the KB does not entail the
  query (NO).

Every engine returns a Result with the answer, the substitutions that were
used and a proof tree (proof_tree.Node).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Tuple

from .logic import (Clause, KnowledgeBase, Subst, Term, Var, format_subst,
                    is_ground, standardize_apart, substitute, unify, variables)
from .proof_tree import Node


@dataclass
class Result:
    method: str
    query: str
    answer: bool
    bindings: Dict[str, str]
    tree: Node
    steps: List[str] = field(default_factory=list)
    elapsed_ms: float = 0.0

    def answer_text(self) -> str:
        if not self.answer:
            return "NO"
        if self.bindings:
            return "YES  " + ", ".join(f"{k} = {v}" for k, v in self.bindings.items())
        return "YES"


def _q(goals: List[Term]) -> str:
    return ", ".join(str(g) for g in goals)


def _pretty_var(v: Var) -> str:
    """L_12 -> L (strip the standardize-apart suffix for display)."""
    base, _, tail = v.name.rpartition("_")
    return base if base and tail.isdigit() else v.name


def _pretty_subst(theta: Subst, vs: List[Var]) -> str:
    parts = [f"{_pretty_var(v)}/{substitute(v, theta)}" for v in vs if substitute(v, theta) != v]
    return "{" + ", ".join(parts) + "}"


# ==========================================================================
# Forward chaining
# ==========================================================================
def _match_body(body: List[Term], index: Dict[str, List[Term]], theta: Subst) -> Iterator[Tuple[Subst, List[Term]]]:
    if not body:
        yield theta, []
        return
    first, rest = body[0], body[1:]
    for fact in index.get(first.functor, []):
        th = unify(first, fact, theta)
        if th is not None:
            for th2, used in _match_body(rest, index, th):
                yield th2, [fact] + used


def forward_chain(kb: KnowledgeBase, goals: List[Term], max_rounds: int = 50) -> Result:
    t0 = time.perf_counter()
    known: Dict[Term, Optional[Tuple[Clause, Subst, List[Term]]]] = {f.head: None for f in kb.facts}
    index: Dict[str, List[Term]] = {}
    for f in known:
        index.setdefault(f.functor, []).append(f)
    steps: List[str] = []
    qvars = [v for g in goals for v in variables(g)]

    def goal_match() -> Optional[Tuple[Subst, List[Term]]]:
        for th, used in _match_body(goals, index, {}):
            return th, used
        return None

    hit = goal_match()
    rnd = 0
    while hit is None and rnd < max_rounds:
        rnd += 1
        new_facts: List[Tuple[Term, Clause, Subst, List[Term]]] = []
        for rule in kb.rules:
            for th, used in _match_body(rule.body, index, {}):
                head = substitute(rule.head, th)
                if head not in known and all(head != n[0] for n in new_facts):
                    new_facts.append((head, rule, th, used))
        if not new_facts:
            break
        for head, rule, th, used in new_facts:
            known[head] = (rule, th, used)
            index.setdefault(head.functor, []).append(head)
            rv = list(dict.fromkeys(variables(rule.head) + [v for b in rule.body for v in variables(b)]))
            steps.append(f"round {rnd}: {rule.label} fires with {format_subst(th, rv)} "
                         f"⇒ {head}")
        hit = goal_match()

    def build(fact: Term) -> Node:
        just = known.get(fact)
        if just is None:
            return Node(str(fact), "given fact", "fact")
        rule, th, used = just
        rvars = []
        for t in [rule.head, *rule.body]:
            for v in variables(t):
                if v not in rvars:
                    rvars.append(v)
        n = Node(str(fact), f"{rule.label}: {format_subst(th, rvars)}")
        for u in used:
            n.add(build(u))
        return n

    if hit is None:
        root = Node(_q(goals), f"fixpoint reached after {rnd} round(s); goal never derived", "fail")
        for s in steps[-6:]:
            root.add(Node(s, status="ok"))
        return Result("forward", _q(goals), False, {}, root, steps, (time.perf_counter() - t0) * 1000)

    th, used = hit
    bindings = {v.name: str(substitute(v, th)) for v in qvars}
    if len(used) == 1:
        root = build(used[0])
        root.status = "goal"
    else:
        root = Node(_q([substitute(g, th) for g in goals]), "conjunction of goals", "goal")
        for u in used:
            root.add(build(u))
    if qvars:
        root.note = (root.note + "; " if root.note else "") + "answer " + format_subst(th, qvars)
    return Result("forward", _q(goals), True, bindings, root, steps, (time.perf_counter() - t0) * 1000)


# ==========================================================================
# Backward chaining
# ==========================================================================
@dataclass
class _Raw:
    goal: Term
    label: str
    cvars: List[Var]
    is_fact: bool
    kids: List["_Raw"]


def _clauses_for(kb: KnowledgeBase, functor: str) -> List[Clause]:
    return [c for c in kb.clauses if c.head.functor == functor]


def _prove(kb, goal: Term, theta: Subst, depth: int, trace: List[str]) -> Iterator[Tuple[Subst, _Raw]]:
    if depth > 40:
        return
    for clause in _clauses_for(kb, goal.functor):
        c = standardize_apart(clause)
        th = unify(goal, c.head, theta)
        if th is None:
            continue
        cv = []
        for t in [c.head, *c.body]:
            for v in variables(t):
                if v not in cv:
                    cv.append(v)
        if c.is_fact():
            trace.append(f"{'  ' * depth}{substitute(goal, th)} matches fact {c.head}")
            yield th, _Raw(goal, c.label, cv, True, [])
        else:
            trace.append(f"{'  ' * depth}{substitute(goal, theta)} ← {c.label}, subgoals: "
                         f"{_q([substitute(b, th) for b in c.body])}")
            for th2, kids in _prove_all(kb, c.body, th, depth + 1, trace):
                yield th2, _Raw(goal, c.label, cv, False, kids)


def _prove_all(kb, goals: List[Term], theta: Subst, depth: int, trace: List[str]) -> Iterator[Tuple[Subst, List[_Raw]]]:
    if not goals:
        yield theta, []
        return
    for th, raw in _prove(kb, goals[0], theta, depth, trace):
        for th2, rest in _prove_all(kb, goals[1:], th, depth, trace):
            yield th2, [raw] + rest


def _to_node(raw: _Raw, theta: Subst) -> Node:
    text = str(substitute(raw.goal, theta))
    if raw.is_fact:
        return Node(text, f"fact {raw.label}", "fact")
    n = Node(text, f"{raw.label}: {_pretty_subst(theta, raw.cvars)}")
    for k in raw.kids:
        n.add(_to_node(k, theta))
    return n


def backward_chain(kb: KnowledgeBase, goals: List[Term]) -> Result:
    t0 = time.perf_counter()
    trace: List[str] = []
    qvars = [v for g in goals for v in variables(g)]
    for th, raws in _prove_all(kb, goals, {}, 0, trace):
        bindings = {v.name: str(substitute(v, th)) for v in qvars}
        if len(raws) == 1:
            root = _to_node(raws[0], th)
        else:
            root = Node(_q([substitute(g, th) for g in goals]), "conjunction of goals")
            for r in raws:
                root.add(_to_node(r, th))
        root.status = "goal"
        if qvars:
            root.note += "; answer " + format_subst(th, qvars)
        return Result("backward", _q(goals), True, bindings, root, trace, (time.perf_counter() - t0) * 1000)
    root = Node(_q(goals), "no clause chain proves the goal", "fail")
    return Result("backward", _q(goals), False, {}, root, trace, (time.perf_counter() - t0) * 1000)


# ==========================================================================
# Resolution refutation (proof by contradiction)
# ==========================================================================
def _neg_clause(lits: List[Term], theta: Subst) -> str:
    if not lits:
        return "□"
    return " ∨ ".join(f"¬{substitute(l, theta)}" for l in lits)


def resolution_refutation(kb: KnowledgeBase, goals: List[Term], max_depth: int = 25,
                          max_nodes: int = 400) -> Result:
    """Linear (SLD) input resolution - complete for Horn clause KBs.

    The negated query ¬q is the start clause.  At each step the left-most
    negative literal is resolved against a KB clause whose positive literal
    unifies with it.  Reaching □ is a contradiction: KB ∧ ¬q is unsatisfiable,
    so KB ⊨ q.  When every branch dead-ends, no contradiction exists and the
    answer is NO.
    """
    t0 = time.perf_counter()
    qvars = [v for g in goals for v in variables(g)]
    steps: List[str] = []
    budget = [max_nodes]
    found: List[Subst] = []

    root = Node(_neg_clause(goals, {}), "negated query (assume the opposite)", "goal")

    def expand(node: Node, lits: List[Term], theta: Subst, depth: int) -> bool:
        if found:
            return True
        if not lits:
            found.append(theta)
            return True
        if depth > max_depth or budget[0] <= 0:
            node.add(Node("search limit reached", status="fail"))
            return False
        first, rest = lits[0], lits[1:]
        cands = _clauses_for(kb, first.functor)
        any_unify = False
        for clause in cands:
            c = standardize_apart(clause)
            th = unify(first, c.head, theta)
            if th is None:
                continue
            any_unify = True
            budget[0] -= 1
            new_lits = c.body + rest
            cv = []
            for t in [c.head, *c.body]:
                for v in variables(t):
                    if v not in cv:
                        cv.append(v)
            used = clause.as_cnf() if not clause.is_fact() else str(clause.head)
            newv = [v for v in th if v not in theta]
            note = f"resolve with {clause.label}: {used}  θ={_pretty_subst(th, newv)}"
            child = node.add(Node(_neg_clause(new_lits, th), note, "empty" if not new_lits else "ok"))
            steps.append(f"{node.text}  +  [{clause.label}] {used}  ⇒  {child.text}")
            if expand(child, new_lits, th, depth + 1):
                return True
        if not any_unify:
            node.add(Node(f"no clause contains {substitute(first, theta)} positively",
                          "branch closed, no contradiction here", "fail"))
        return False

    ok = expand(root, list(goals), {}, 0)
    if ok:
        th = found[0]
        bindings = {v.name: str(substitute(v, th)) for v in qvars}
        if qvars:
            root.note += "; answer " + format_subst(th, qvars)
        return Result("resolution", _q(goals), True, bindings, root, steps, (time.perf_counter() - t0) * 1000)
    root.note += "; every branch closed without □ ⇒ KB ⊭ query"
    return Result("resolution", _q(goals), False, {}, root, steps, (time.perf_counter() - t0) * 1000)


def ask(kb: KnowledgeBase, goals: List[Term], method: str) -> Result:
    return {"forward": forward_chain, "backward": backward_chain,
            "resolution": resolution_refutation}[method](kb, goals)
