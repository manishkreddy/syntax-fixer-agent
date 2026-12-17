# AI Agent for Correcting Syntax Errors in GitHub Repos

An offline, knowledge-based AI agent that finds and repairs Python syntax errors. It reasons over a first-order-logic
knowledge base using forward chaining, backward chaining and resolution refutation (proof by contradiction).
**It uses no external APIs.**

* **Phase 2 code:** [`phase2/`](phase2/). See [`phase2/README.md`](phase2/README.md) for how to run it.
* **Knowledge base:** [`phase2/knowledge_base.pl`](phase2/knowledge_base.pl)
* **Report:** [`report/Phase2_Report.pdf`](report/Phase2_Report.pdf) (regenerate with `python report/generate_report.py`)

Quick start (Python 3.8+, nothing to install):

```bash
cd phase2
python main.py demo
```
