"""Entry shim so the organisers' evaluate.py can load the package.

    python bench/evaluate.py --agent agent_entry.py
"""
from precog.agent import Agent  # noqa: F401
