"""Incremental belief engine for anticipatory commerce.

The public entry point is :class:`precog.agent.Agent`, which is what the
organisers' ``evaluate.py`` instantiates. Everything else in this package is
support machinery for that class.

Design in one line: the posterior over the catalogue is a Python bigint used as
a 1074-bit set, so narrowing the catalogue on every word is a single AND.
"""
from .agent import Agent  # noqa: F401

__all__ = ["Agent"]
__version__ = "0.1.0"
