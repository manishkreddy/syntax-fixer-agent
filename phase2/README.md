# Phase 2 – Offline AI Agent for Correcting Syntax Errors in GitHub Repos

The agent finds and fixes Python syntax errors using a **first-order logic
knowledge base** and three inference methods it implements itself:

* **Forward chaining** (data-driven)
* **Backward chaining** (goal-driven, SLD resolution)
* **Resolution refutation**, i.e. proof by contradiction (negate the query, look for the empty clause □)

**It uses no external APIs.** There are no LLM calls, no web services and no
third-party packages, only the Python 3 standard library. It runs fully offline.
The only network step is an optional `git clone` when you give it a GitHub URL,
and that uses the git protocol, not an API.

## Requirements

* Python 3.8 or newer (tested on 3.13)
* `git` (only needed to scan a repository by URL)

Nothing to install: `pip install` is **not** needed.

## How to run

All commands are run from inside the `phase2` folder:

```bash
cd phase2
```

**1. Quick demo** (diagnose and repair `examples/buggy_calc.py`, then answer a question with all three methods):

```bash
python main.py demo
```

**2. Fix a file** (shows the errors, the fixes, the repaired code, and whether it compiles afterwards):

```bash
python main.py fix examples/student_grades.py
```

Add `--write` to save the repaired file.

**3. Ask a question** in plain English or as a logic query, and see the proof trees:

```bash
python main.py ask examples/buggy_calc.py "what is wrong with line 5" --method all --why
```

```bash
python main.py ask examples/buggy_calc.py "missing_colon(l4)" --method resolution
```

`--method` can be `forward`, `backward`, `resolution` or `all`. `--why` adds a plain-English explanation.

Understood questions: *what is wrong with line N*, *how do I fix line N*,
*is line N missing a colon*, *which lines have errors*, *does the file have errors*,
or any logic query such as `fix(l6, A)` or `syntax_error(L, E)`.

**4. Interactive chat about a file:**

```bash
python main.py chat examples/buggy_calc.py
```

**5. Scan and repair a whole GitHub repository** (or a local folder):

```bash
python main.py scan https://github.com/<user>/<repo> --out fixed_repo
```

Files that already compile are never modified. Use `--in-place` instead of `--out` to edit a local folder directly.

**6. See the facts the agent extracts from a file:**

```bash
python main.py facts examples/buggy_calc.py
```

**7. Tests and evaluation:**

```bash
python -m unittest discover -s tests
```

```bash
python evaluation/evaluate.py
```

```bash
python evaluation/mutation_test.py https://github.com/psf/requests --per-type 40
```

## How it works

```
 source file ──► fact_extractor.py ──► facts      ┐
                 (perception)          line(l1).   │
                                       starts_with(l1, def).
                                       lacks_colon(l1). ...
                                                   ├─► inference.py ─► syntax_error(l1, missing_colon)
 knowledge_base.pl ── rules ───────────────────────┘   (forward /       fix(l1, append(':'))
   missing_colon(L) :- compound_header(L), lacks_colon(L).   backward /         │
   fix(L, append(':')) :- missing_colon(L).                  resolution)        ▼
                                                                         agent.py applies the fix,
                                                                         repeats, then verifies with compile()
```

1. **Perceive.** `agent/fact_extractor.py` scans the text and states only what it observes (which word starts each line, whether there is a top-level `:`, which brackets are left open, indentation relations). It does not use `ast`, because that stops at the first error.
2. **Reason.** The facts are added to `knowledge_base.pl`. Rules classify errors (`syntax_error/2`) and choose corrections (`fix/2`).
3. **Act.** `agent/agent.py` applies every derived `fix`, re-runs the reasoning (one fix can expose another), and finally checks the result with Python's built-in `compile()`.

## Files

| Path | Purpose |
|---|---|
| `knowledge_base.pl` | **The knowledge base**: language facts, 10 error-detection rules, error classification and fix rules |
| `agent/logic.py` | Terms, unification (with occurs check), substitutions, KB parser |
| `agent/inference.py` | Forward chaining, backward chaining, resolution refutation; every method returns a proof tree |
| `agent/fact_extractor.py` | Turns source code into ground facts |
| `agent/agent.py` | The agent: diagnose, repair, natural-language questions, "why" explanations |
| `agent/repo_scanner.py` | Clones a repo (`git clone`) or walks a folder and repairs every `.py` file |
| `main.py` | Command-line interface |
| `examples/` | Buggy sample programs |
| `evaluation/` | 10-query evaluation and mutation test on real repositories |
| `tests/` | Unit tests |

## Errors it handles

| Error | Example | Fix |
|---|---|---|
| Missing `:` after a block header | `def f(x)` | `def f(x):` |
| Unclosed bracket | `print("hi"` | `print("hi")` |
| Mismatched bracket | `[1, 2)` | `[1, 2]` |
| Extra closing bracket | `x = f(1))` | `x = f(1)` |
| Unterminated string | `s = "abc` | `s = "abc"` |
| `=` instead of `==` in a condition | `if x = 1:` | `if x == 1:` |
| Python 2 print | `print "x"` | `print("x")` |
| Misspelt keyword | `retrun x`, `whlie`, `improt` | `return x`, `while`, `import` |
| Missing indentation | body of a block not indented | indent it |
| Unexpected indentation | indented line after a plain statement | dedent it |

Limitations: errors not described in the KB (for example missing commas in `[1 2 3]`) get the answer **NO**. The agent does not guess. New errors are supported by adding rules to `knowledge_base.pl`.

## Results (see `evaluation/`)

* 10 evaluation queries: 9/10 correct (the 10th, a missing comma, is outside the KB and is answered NO rather than guessed).
* Mutation test: one error was injected into valid files from psf/requests, pallets/click and pallets/flask. The agent restored the exact original code in **281 of 283 cases (99.3%)**.
* False positives: **0** in 211 valid Python files from the same repositories.
