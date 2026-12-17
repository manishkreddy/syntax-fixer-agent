"""Offline AI agent that finds and corrects Python syntax errors using a
first-order logic knowledge base (forward chaining, backward chaining and
resolution refutation). No external APIs are used."""
from .agent import SyntaxAgent, explain, nl_to_query  # noqa: F401
