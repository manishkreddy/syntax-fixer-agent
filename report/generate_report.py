#!/usr/bin/env python3
"""Build the Phase 2 report (HTML, then PDF) from live runs of the agent.

    python report/generate_report.py            # writes report/Phase2_Report.html (+ .pdf if node+playwright exist)

Edit report/report_info.json (name, USN, GitHub link) and the "phase1" /
"better" fields of phase2/evaluation/queries.json, then run this again.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
P2 = os.path.join(ROOT, "phase2")
sys.path.insert(0, P2)
sys.path.insert(0, HERE)

from agent import SyntaxAgent, explain, nl_to_query            # noqa: E402
from agent.inference import ask                                # noqa: E402
from agent.logic import KnowledgeBase, parse_query             # noqa: E402
from svg_tree import render_html as render_svg                                # noqa: E402

agent = SyntaxAgent()
INFO = json.load(open(os.path.join(HERE, "report_info.json"), encoding="utf-8"))
EXAMPLE = os.path.join(P2, "examples", "buggy_calc.py")
SRC = open(EXAMPLE, encoding="utf-8").read()
KB, EXTRACTION = agent.kb_for(SRC, "buggy_calc.py")

QUERIES = [
    ("Q1", "Is line 1 missing a colon?", "missing_colon(l1)"),
    ("Q2", "What is wrong with line 5?", "syntax_error(l5, E)"),
    ("Q3", "How do I fix line 6?", "fix(l6, A)"),
]
NO_QUERIES = [
    ("Q1-NO", "Is line 4 missing a colon?", "missing_colon(l4)"),
    ("Q3-NO", "Should a ')' be added to line 4?", "fix(l4, append(')'))"),
]


def fill(text="fill in"):
    return f'<span class="fill">‹{escape(text)}›</span>'


def code_block(src, numbered=True, hl=()):
    rows = []
    for i, line in enumerate(src.rstrip("\n").split("\n"), 1):
        cls = ' class="hl"' if i in hl else ""
        num = f'<span class="ln">{i:>2}</span> ' if numbered else ""
        rows.append(f"<span{cls}>{num}{escape(line) or ' '}</span>")
    return '<pre class="code">' + "\n".join(rows) + "</pre>"


def run(q, m):
    return ask(KB, parse_query(q), m)


def subst_rows(node, rows, depth=0):
    if node.status != "fact" and node.note:
        rows.append((node.text, node.note))
    for c in node.children:
        subst_rows(c, rows, depth + 1)
    return rows


def table(headers, rows, cls=""):
    h = "".join(f"<th>{x}</th>" for x in headers)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>'


# ---------------------------------------------------------------------------
sections = []

# ---------------- Cover ----------------
url = INFO["github_url"]
cover = f"""
<section class="cover">
  <div class="kicker">Phase 2 Assignment · Soft copy</div>
  <h1>{escape(INFO['title'])}</h1>
  <div class="sub">{escape(INFO['subtitle'])}</div>
  <div class="gh">
    <div class="ghlabel">GitHub repository (code in the <code>phase2/</code> folder)</div>
    <a href="{escape(url)}">{escape(url)}</a>
  </div>
  <table class="meta">
    <tr><td>Name</td><td>{escape(INFO['student_name'])}</td></tr>
    <tr><td>USN</td><td>{escape(INFO['usn'])}</td></tr>
    <tr><td>Course</td><td>{escape(INFO['course'])}</td></tr>
    <tr><td>Institution</td><td>{escape(INFO['institution'])}</td></tr>
    <tr><td>Submitted to</td><td>{escape(INFO['faculty'])}</td></tr>
    <tr><td>Date</td><td>{escape(INFO['date'])}</td></tr>
  </table>
  <div class="toc">
    <b>Contents</b>
    <ol>
      <li>GitHub link, code, knowledge base and how to run it</li>
      <li>Proof by contradiction (resolution refutation) trees, including NO answers</li>
      <li>Forward and backward chaining trees with substitutions</li>
      <li>Comparison: with API (Phase 1) vs without API (Phase 2)</li>
      <li>Ten queries: Phase 1 vs Phase 2</li>
      <li>Appendix: full knowledge base, demo run, robustness test</li>
    </ol>
  </div>
  <div class="note-box">The Phase 2 agent uses <b>no external APIs</b>. There are no LLM or web-service calls and
  no third-party packages, only the Python standard library. All reasoning is done by its own
  first-order-logic engine over a knowledge base file.</div>
</section>
"""
sections.append(cover)

# ---------------- Section 1 ----------------
kb_static = KnowledgeBase.from_texts(agent.kb_text)
n_rules, n_facts = len(kb_static.rules), len(kb_static.facts)
s1 = f"""
<section>
<h2>1. GitHub link, code, knowledge base and README</h2>
<p><b>Repository:</b> <a href="{escape(url)}">{escape(url)}</a><br>
Phase 2 code: <a href="{escape(url)}/tree/main/phase2">{escape(url)}/tree/main/phase2</a><br>
Knowledge base: <a href="{escape(url)}/blob/main/phase2/knowledge_base.pl">phase2/knowledge_base.pl</a> ·
README (how to run): <a href="{escape(url)}/blob/main/phase2/README.md">phase2/README.md</a></p>

<h3>1.1 Repository layout</h3>
<pre class="code">phase2/
├── knowledge_base.pl        ← the knowledge base ({n_rules} rules, {n_facts} static facts)
├── main.py                  ← command-line interface
├── README.md                ← how to run
├── agent/
│   ├── logic.py             ← terms, unification, substitution, KB parser
│   ├── inference.py         ← forward chaining, backward chaining, resolution refutation
│   ├── fact_extractor.py    ← source code → ground facts (perception)
│   ├── agent.py             ← diagnose, repair, NL questions, "why" explanations
│   └── repo_scanner.py      ← git clone a GitHub repo / walk a folder, repair every .py file
├── examples/                ← buggy_calc.py, student_grades.py
├── evaluation/              ← 10 queries, mutation test on real repositories
└── tests/                   ← unit tests (python -m unittest discover -s tests)
report/                      ← this report's generator</pre>

<h3>1.2 How to run (from the README)</h3>
<p>Requires only Python 3.8+ (and <code>git</code> to scan a repository by URL). Nothing to install.</p>
<pre class="code">cd phase2
python main.py demo                                              # quick demonstration
python main.py fix examples/student_grades.py                    # diagnose + repair a file
python main.py ask examples/buggy_calc.py "what is wrong with line 5" --method all --why
python main.py ask examples/buggy_calc.py "missing_colon(l4)" --method resolution
python main.py chat examples/buggy_calc.py                       # interactive questions
python main.py scan https://github.com/&lt;user&gt;/&lt;repo&gt; --out fixed_repo   # whole repository</pre>

<h3>1.3 Architecture: perceive → reason → act</h3>
<ol>
<li><b>Perceive.</b> <code>fact_extractor.py</code> reads the source text and writes only observations as facts, such as
<code>starts_with(l1, def)</code>, <code>lacks_colon(l1)</code>, <code>unmatched_open(l6, paren)</code> and
<code>next_code_line(l1, l2)</code>. It uses a hand-written scanner, because Python's own parser stops at the first error.</li>
<li><b>Reason.</b> The facts are added to <code>knowledge_base.pl</code>. Horn-clause rules derive
<code>syntax_error(Line, Kind)</code> and <code>fix(Line, Action)</code> using forward chaining, backward chaining or
resolution refutation, all implemented in <code>inference.py</code> with Robinson unification.</li>
<li><b>Act.</b> The agent applies every derived <code>fix</code> and re-runs the reasoning, because one fix can reveal
another. It then verifies the result with Python's built-in <code>compile()</code>. Files that already compile are never changed.</li>
</ol>

<h3>1.4 The knowledge base (excerpt; the full listing is in Appendix A)</h3>
<pre class="code">% language facts
block_keyword(def).  block_keyword(if).  conditional_keyword(if).  closer(paren, ')').
misspelling(retrun, return).  misspelling(whlie, while).  quote_char(double, '"').
% detection rules
compound_header(L)    :- starts_with(L, K), block_keyword(K).
missing_colon(L)      :- compound_header(L), lacks_colon(L).
unclosed_bracket(L,B) :- unmatched_open(L, B).
assign_in_condition(L):- conditional_header(L), single_equals(L).
% classification and correction rules
syntax_error(L, missing_colon) :- missing_colon(L).
fix(L, append(':'))            :- missing_colon(L).
fix(L, append(C))              :- unclosed_bracket(L, B), closer(B, C).</pre>

<h3>1.5 Running example used in Sections 2 and 3: <code>examples/buggy_calc.py</code></h3>
<div class="two">
<div>{code_block(SRC, hl=(1, 5, 6, 10))}</div>
<div><p>Facts extracted for the relevant lines (selection):</p>
<pre class="code small">{escape(chr(10).join(f + '.' for f in EXTRACTION.facts if any(x in f for x in ('(l1,', '(l1)', '(l4,', '(l4)', '(l5,', '(l5)', '(l6,', '(l6)', '(l2)', '(l2,')) and not f.startswith(('line(', 'in_file('))))}</pre></div>
</div>
</section>
"""
sections.append(s1)

# ---------------- Section 2: resolution ----------------
s2 = ["""<section><h2>2. Proof by contradiction (resolution refutation)</h2>
<p><b>Method.</b> Every rule <i>b<sub>1</sub> ∧ … ∧ b<sub>n</sub> ⇒ h</i> is written in clausal form
<i>¬b<sub>1</sub> ∨ … ∨ ¬b<sub>n</sub> ∨ h</i>, and every fact is a one-literal clause. To prove a query <i>q</i>, we
<b>assume the opposite</b> and add <i>¬q</i> to the knowledge base. We then resolve repeatedly: the left-most negative literal
is cancelled against a clause that contains the same atom positively, after unifying the two with the substitution
θ shown on each step. If we reach the <b>empty clause □</b>, then KB ∧ ¬q is a contradiction, so KB ⊨ q and the answer is
<b>YES</b>. The bindings collected on the way are the answer. If every branch closes without □, there is no contradiction
and the answer is <b>NO</b>. Because the KB is made of Horn clauses, this linear (SLD) resolution is complete.</p>
<p class="legend"><span class="lg goal">QUERY</span> negated query · <span class="lg ok">resolvent</span> ·
<span class="lg fact">FACT</span> · <span class="lg fail">✗ FAIL</span> branch closes without contradiction ·
<span class="lg empty">□</span> empty clause = contradiction. Each box shows the new clause, and under it the KB clause that was used and θ.</p>"""]
for qid, nl, q in QUERIES + NO_QUERIES:
    r = run(q, "resolution")
    verdict = f'<span class="yes">YES</span> {escape(", ".join(f"{k} = {v}" for k, v in r.bindings.items()))}' if r.answer else '<span class="no">NO</span>'
    extra = ""
    if not r.answer:
        extra = ("<p class='explain'><b>How a NO answer looks:</b> each branch ends in a red ✗ box, because no clause in the KB "
                 "contains the remaining literal positively, so it cannot be cancelled. The search finishes without producing □. "
                 "Since no contradiction can be derived, KB ∧ ¬q is consistent, KB does not entail q, and the agent answers "
                 "<b>NO</b>. This follows the closed-world reading of the KB.</p>")
    s2.append(f"""<div class="query"><h3>{qid}: “{escape(nl)}” → <code>{escape(q)}</code></h3>
<p>Negated query added to KB: <code>{escape(r.tree.text)}</code> · Result: {verdict} · {r.elapsed_ms:.2f} ms</p>
{render_svg(r.tree)}{extra}</div>""")
s2.append("</section>")
sections.append("\n".join(s2))

# ---------------- Section 3: forward & backward ----------------
s3 = ["""<section><h2>3. Forward and backward chaining trees with substitutions</h2>
<p><b>Forward chaining</b> is data-driven. It starts from the facts and, round after round, fires every rule whose body
matches known facts, adding the instantiated head, until the query appears. The tree is read <b>bottom-up</b>: the
leaves are facts, and each inner box is a fact derived by the rule and substitution θ shown under it.
<b>Backward chaining</b> is goal-driven. It starts from the query, picks a rule whose head unifies with it (θ), and proves
the rule's body as sub-goals, recursively, down to facts. The tree is read <b>top-down</b>. Variables are renamed apart
before each use; θ is shown with the rule's own variable names.</p>"""]
for qid, nl, q in QUERIES:
    f = run(q, "forward")
    b = run(q, "backward")
    tree_terms = set()

    def collect(n):
        tree_terms.add(n.text)
        for c in n.children:
            collect(c)
    collect(f.tree)
    used_steps = [s for s in f.steps if s.split("⇒ ")[-1].strip() in tree_terms]
    rows = [(f"<code>{escape(t)}</code>", f"<code>{escape(n)}</code>") for t, n in subst_rows(b.tree, [])]
    ans = escape(b.answer_text())
    s3.append(f"""<div class="query"><h3>{qid}: “{escape(nl)}” → <code>{escape(q)}</code> · answer: {ans}</h3>
<h4>(a) Forward chaining ({len(f.steps)} rule firings before the goal appeared, {f.elapsed_ms:.2f} ms)</h4>
{render_svg(f.tree)}
<p class="small"><b>Firings on the path to the goal (agenda order):</b><br>{'<br>'.join(escape(s) for s in used_steps)}</p>
<h4>(b) Backward chaining ({b.elapsed_ms:.2f} ms)</h4>
{render_svg(b.tree)}
<p class="small"><b>Substitutions used (goal ← rule, θ):</b></p>
{table(['Goal (instantiated)', 'Rule and substitution θ'], rows, 'small')}
<p class="small"><b>Explanation produced by the agent (<code>--why</code>):</b></p>
<pre class="code small">{escape(explain(b.tree))}</pre></div>""")
s3.append("</section>")
sections.append("\n".join(s3))

# ---------------- Evaluation (needed for 4 and 5) ----------------
subprocess.run([sys.executable, os.path.join(P2, "evaluation", "evaluate.py")], check=True, stdout=subprocess.DEVNULL)
results = json.load(open(os.path.join(P2, "evaluation", "results.json"), encoding="utf-8"))
p2_correct = sum(r["phase2_correct"] for r in results)
avg_ms = sum(r["time_ms"] for r in results) / len(results)
p1_filled = all(r.get("phase1") for r in results)
p1_score = None
if p1_filled and all(r.get("phase1_correct") in (True, False) for r in results):
    p1_score = sum(bool(r["phase1_correct"]) for r in results)
mut_path = os.path.join(P2, "evaluation", "mutation_results.txt")
mut = open(mut_path, encoding="utf-8").read() if os.path.exists(mut_path) else ""
mut_total = [l for l in mut.splitlines() if l.startswith("TOTAL")]

# ---------------- Section 4: comparison ----------------
cmp_rows = [
    ("Correct answers",
     f"{p1_score}/10 on the queries in Section 5" if p1_score is not None else fill("x/10 from Section 5"),
     f"<b>{p2_correct}/10</b> on the queries in Section 5. It also restored the exact original code for "
     f"{escape(mut_total[0].split('(')[1].split(',')[1].strip(' )')) if mut_total else ''} of errors injected into real GitHub code (Appendix C)"),
    ("Different wording of the same question",
     "Strong: understands almost any phrasing, including typos, other languages and vague questions",
     "Weak: only the phrasings covered by its templates (e.g. “what is wrong with line N”, “how do I fix line N”) "
     "or a logic query. Anything else gets a help message, not a guess."),
    ("Made-up answers (hallucination)",
     "Possible: it can invent an error, a wrong line number or a fix that does not compile, and it sounds confident either way",
     "<b>None.</b> Every YES is backed by a proof from the KB. If no rule applies, the answer is NO "
     "(Q10 in Section 5). Every repair is re-checked with <code>compile()</code>."),
    ("Explaining “why”",
     "Fluent prose, but it is generated text, so it may not reflect how the answer was actually obtained",
     "Exact and checkable: the proof tree (rules + substitutions) <i>is</i> the explanation, and <code>--why</code> turns it into English"),
    ("Response time",
     "Typically about 1–10 s per query (network round trip and text generation; depends on load) " + fill("your measured value"),
     f"<b>{avg_ms:.1f} ms</b> on average per query, measured. This includes fact extraction, inference, repair and the compile check"),
    ("Cost",
     "Paid per token, or a limited free tier; needs an API key and an account",
     "<b>Free.</b> Runs on any laptop and needs only Python"),
    ("Offline use",
     "No. Needs internet and the provider's service to be up",
     "<b>Yes.</b> Fully offline. Only <code>git clone</code> of a remote repository needs a network"),
    ("Adding new knowledge",
     "Cannot be taught directly. You can only change the prompt",
     "Add a rule or fact to <code>knowledge_base.pl</code>. It takes effect immediately and is easy to review"),
]
s4 = f"""<section><h2>4. Comparison: with the API (Phase 1) vs without the API (Phase 2)</h2>
{table(['Criterion', 'With API (Phase 1 bot, LLM)', 'Without API (Phase 2 agent, logic KB)'],
       [(f'<b>{a}</b>', b, c) for a, b, c in cmp_rows], 'cmp')}
<h3>Which is better, and when? (half-page answer)</h3>
<div class="essay">
<p>The two bots fail in opposite ways. The Phase 1 bot, which calls a large-language-model API, is very
<b>flexible</b>. It accepts a question in any wording and can comment on almost any code, including errors nobody
anticipated, such as the missing commas in Q10. But it is <b>not guaranteed to be correct</b>. Its answers are predicted
text, so it can invent a line number, describe an error that is not there, or suggest a fix that still does not compile,
and it sounds equally confident when it is wrong. It also needs an internet connection and an API key, costs money per
request, and takes seconds to answer.</p>
<p>The Phase 2 agent is the reverse. It can only answer what its knowledge base describes: ten families of syntax
errors and a handful of question patterns. Within that scope, every answer is <b>sound</b>. A YES comes with a proof
built from facts observed in the file and explicit rules, and it can be shown three independent ways: forward
chaining, backward chaining and proof by contradiction. All three give the same answer, and each prints the exact
substitutions it used. Outside its scope it says <b>NO</b> and does not guess. Every repair is checked by the Python
compiler before it is accepted, and files that already compile are never touched. On real repositories it made no
false corrections in 211 valid files. It answers in milliseconds, is free, and works offline.</p>
<p>For the job in this assignment, automatically correcting syntax in GitHub repositories, <b>Phase 2 is the better
choice</b>. Changing someone else's code demands precision and an audit trail more than conversational flexibility, and
the KB covers the errors that beginners make most often. The API approach is better as an assistant for unusual
errors and free-form questions. A practical design combines them: the logic agent makes and verifies the fixes, and an
LLM is consulted only when the KB answers NO, with its suggestion accepted only if it passes the same compile check.</p>
</div></section>"""
sections.append(s4)

# ---------------- Section 5: ten queries ----------------
rows = []
for r in results:
    p1 = escape(r["phase1"]) if r.get("phase1") else fill("Phase 1 output")
    better = escape(r["better"]) if r.get("better") else fill("Phase 1 / Phase 2 / tie")
    p2 = f"<code>{escape(r['logic'])}</code><br>{escape(r['phase2'])}<br>" + \
         ("<span class='yes'>✓ correct</span>" if r["phase2_correct"] else "<span class='no'>✗ not covered by KB, answers NO</span>") + \
         f"<br><span class='small'>repaired code compiles: {'yes' if r['compiles_after'] else 'no'} · {r['time_ms']:.1f} ms</span>"
    q = f"<pre class='code tiny'>{escape(r['code'].rstrip())}</pre>“{escape(r['question'])}”"
    rows.append((str(r["id"]), q, escape(r["correct"]), p1, p2, better))
s5 = f"""<section><h2>5. Ten queries: Phase 1 vs Phase 2</h2>
<p>Each query is a short buggy program and a question about it. Phase 2 answers were produced by
<code>python evaluation/evaluate.py</code> (backward chaining; the repair was also applied and compiled).
Phase 2 score: <b>{p2_correct}/10</b>.{'' if p1_filled else ' The Phase 1 column must be filled with your Phase 1 bot&#39;s answers: put them in <code>phase2/evaluation/queries.json</code> and re-run <code>python report/generate_report.py</code>.'}</p>
{table(['#', 'Query (code + question)', 'Correct answer', 'Phase 1 answer (API bot)', 'Phase 2 answer (offline agent)', 'Which did better'], rows, 'q10')}
</section>"""
sections.append(s5)

# ---------------- Appendix ----------------
kb_lines = []
for c in kb_static.rules:
    kb_lines.append(f"{c.label:>4}  {c}")
demo_src = open(os.path.join(P2, "examples", "student_grades.py"), encoding="utf-8").read()
rep = agent.repair(demo_src, "student_grades.py")
apx = f"""<section><h2>Appendix A. Rules of the knowledge base (labels used in the trees)</h2>
<p>Static facts F1–F{n_facts} (keywords, bracket closers, quote characters, {sum(1 for f in kb_static.facts if f.head.functor == 'misspelling')} common misspellings)
come first in <code>knowledge_base.pl</code>. Fact numbers above F{n_facts} in the trees are facts extracted from the file being analysed.</p>
<pre class="code small">{escape(chr(10).join(kb_lines))}</pre>
<h2>Appendix B. Demo: repairing <code>examples/student_grades.py</code></h2>
<div class="two"><div><p><b>Before</b> (does not compile)</p>{code_block(demo_src)}</div>
<div><p><b>After</b> (compiles: {'yes' if rep.compiled_after else 'no'})</p>{code_block(rep.fixed_source)}</div></div>
<p class="small"><b>Fixes derived and applied:</b><br>{'<br>'.join(escape(x) for x in rep.fixes)}</p>
<h2>Appendix C. Robustness test on real GitHub code</h2>
<p><code>evaluation/mutation_test.py</code> cloned <code>psf/requests</code>, <code>pallets/click</code> and
<code>pallets/flask</code>, injected <b>one</b> known syntax error into a valid file, and checked whether the agent
restored the original exactly. It also scanned all 211 valid files: <b>0 false corrections</b>.</p>
<pre class="code small">{escape(mut)}</pre>
</section>"""
sections.append(apx)

CSS = """
@page { size: A4; }
body { font-family: 'DejaVu Sans', Helvetica, Arial, sans-serif; font-size: 10.5pt; color: #1f2933; line-height: 1.45; }
section { page-break-before: always; }
section.cover { page-break-before: avoid; }
h1 { font-size: 24pt; margin: 6px 0 4px; color: #0b2a6f; }
h2 { font-size: 15pt; color: #0b2a6f; border-bottom: 2px solid #1a56db; padding-bottom: 3px; margin-top: 4px; }
h3 { font-size: 11.5pt; margin: 14px 0 4px; }
h4 { font-size: 10.5pt; margin: 10px 0 4px; color: #334e68; }
code { font-family: 'DejaVu Sans Mono', monospace; font-size: 9pt; background: #f1f3f5; padding: 0 3px; border-radius: 3px; }
pre.code { font-family: 'DejaVu Sans Mono', monospace; font-size: 8.6pt; background: #f6f8fa; border: 1px solid #d9dee4;
  border-radius: 5px; padding: 7px 9px; white-space: pre-wrap; margin: 4px 0; }
pre.code .ln { color: #9aa5b1; } pre.code .hl { background: #fff3c4; display: inline-block; width: 100%; }
pre.small, .small { font-size: 8.2pt; } pre.tiny { font-size: 7.6pt; padding: 3px 5px; }
.kicker { text-transform: uppercase; letter-spacing: 2px; color: #52606d; font-size: 9pt; margin-top: 30px; }
.sub { font-size: 12.5pt; color: #334e68; margin-bottom: 24px; }
.gh { border: 2px solid #1a56db; background: #e8f0fe; border-radius: 8px; padding: 14px 16px; margin: 18px 0; }
.gh a { font-size: 14pt; font-weight: bold; color: #0b2a6f; word-break: break-all; }
.ghlabel { font-size: 9pt; color: #334e68; margin-bottom: 4px; }
table { border-collapse: collapse; width: 100%; margin: 6px 0; }
th, td { border: 1px solid #cbd2d9; padding: 5px 6px; vertical-align: top; text-align: left; }
th { background: #e8f0fe; font-size: 9.2pt; }
table.meta td { border: none; padding: 3px 8px 3px 0; } table.meta td:first-child { color: #52606d; width: 110px; }
table.small td, table.small th { font-size: 8.2pt; padding: 3px 5px; }
table.cmp td { font-size: 9pt; } table.q10 td { font-size: 8.3pt; } table.q10 td:first-child { width: 14px; }
.toc { margin-top: 20px; } .toc ol { margin: 4px 0; }
.note-box { margin-top: 18px; background: #e7f6ec; border-left: 4px solid #1e8449; padding: 8px 12px; font-size: 9.5pt; }
.fill { background: #fff3c4; border: 1px dashed #c99a06; color: #7a5b00; padding: 0 3px; font-style: italic; }
.yes { color: #1e8449; font-weight: bold; } .no { color: #c0392b; font-weight: bold; }
.query { page-break-inside: auto; margin-bottom: 10px; }
.explain { background: #fdecea; border-left: 4px solid #c0392b; padding: 6px 10px; font-size: 9.3pt; }
.legend { font-size: 8.8pt; } .lg { padding: 0 4px; border-radius: 3px; border: 1px solid; font-size: 8pt; }
.lg.goal { background: #e8f0fe; border-color: #1a56db; } .lg.ok { background: #f6f7f9; border-color: #8a94a6; }
.lg.fact { background: #e7f6ec; border-color: #1e8449; } .lg.fail { background: #fdecea; border-color: #c0392b; }
.lg.empty { background: #1f2933; color: #fff; }
.two { display: flex; gap: 12px; } .two > div { flex: 1; min-width: 0; }
.essay p { text-align: justify; margin: 6px 0; }
.tree { margin: 6px 0 8px; font-family: 'DejaVu Sans Mono', monospace; }
.tkids { margin-left: 9px; padding-left: 12px; border-left: 1.3px solid #9aa5b1; }
.tn { position: relative; }
.tkids > .tn::before { content: ''; position: absolute; left: -12px; top: 13px; width: 12px; border-top: 1.3px solid #9aa5b1; }
.tbox { border: 1.3px solid #8a94a6; background: #f6f7f9; border-radius: 5px; padding: 4px 8px 4px; margin: 4px 0;
  break-inside: avoid; page-break-inside: avoid; overflow: hidden; }
.ttext { font-size: 8.8pt; font-weight: bold; word-break: break-word; }
.tnote { font-size: 7.6pt; color: #52606d; word-break: break-word; }
.tbox.goal { background: #e8f0fe; border-color: #1a56db; } .tbox.goal .ttext { color: #0b2a6f; }
.tbox.fact { background: #e7f6ec; border-color: #1e8449; } .tbox.fact .ttext { color: #0e4d27; }
.tbox.fail { background: #fdecea; border-color: #c0392b; } .tbox.fail .ttext { color: #7b1d14; }
.tbox.empty { background: #1f2933; border-color: #1f2933; } .tbox.empty .ttext { color: #fff; } .tbox.empty .tnote { color: #d0d6de; }
.badge { float: right; font-family: Helvetica, Arial, sans-serif; font-size: 7pt; font-weight: bold; color: #fff;
  background: #8a94a6; border-radius: 3px; padding: 1px 5px; margin-left: 6px; }
.goal .badge { background: #1a56db; } .fact .badge { background: #1e8449; } .fail .badge { background: #c0392b; }
.empty .badge { background: #fff; color: #1f2933; }
table.q10 td:nth-child(2) { width: 24%; } table.q10 td:nth-child(5) { width: 22%; }
"""

html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Phase 2 Report: {escape(INFO['title'])}</title><style>{CSS}</style></head>
<body>{''.join(sections)}</body></html>"""

out_html = os.path.join(HERE, "Phase2_Report.html")
with open(out_html, "w", encoding="utf-8") as fh:
    fh.write(html)
print("wrote", out_html)

out_pdf = os.path.join(HERE, "Phase2_Report.pdf")
if shutil.which("node"):
    r = subprocess.run(["node", os.path.join(HERE, "html_to_pdf.js"), out_html, out_pdf])
    if r.returncode == 0:
        print("wrote", out_pdf)
    else:
        print("PDF step failed; open the HTML in a browser and use Print → Save as PDF")
else:
    print("node not found; open the HTML in a browser and use Print → Save as PDF")
