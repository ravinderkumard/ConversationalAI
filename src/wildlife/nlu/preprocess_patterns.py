"""Patterns used by preprocess.py.

Kept apart from the cleaning logic, in the same way as entity_patterns.py and
rule_patterns.py, so the word lists can be read and changed on their own.
"""
from __future__ import annotations

import re

# Contractions expanded in the lower-cased text, so the intent rules only have
# to handle one spelling ("didn't" -> "did not"). Applied in this order:
# irregular forms first, then the generic "n't" rule.
CONTRACTIONS = [
    (re.compile(r"\bcan't\b"), "cannot"),
    (re.compile(r"\bwon't\b"), "will not"),
    (re.compile(r"\bshan't\b"), "shall not"),
    (re.compile(r"\blet's\b"), "let us"),
    (re.compile(r"\bi'm\b"), "i am"),
    (re.compile(r"\b(what|who|where|how|that|there|here)'s\b"), r"\1 is"),
    (re.compile(r"\b(\w+)n't\b"), r"\1 not"),
]
