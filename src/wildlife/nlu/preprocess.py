"""Input preprocessing: turn a raw message into clean text for the parser.

What it does, in order:
  1. rejects input that is not text, is empty, or is too long;
  2. normalises Unicode (NFKC), curly quotes and dash variants (a real minus
     sign must survive, otherwise "-20 g" would silently become "20 g");
  3. replaces control characters and collapses whitespace;
  4. builds a lower-cased copy with contractions expanded ("didn't" ->
     "did not"), so the intent rules only have to handle one spelling.

The original text is kept untouched in ``Cleaned.original`` for the record.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

MAX_LENGTH = 500

# Error codes, shared with the dialogue layer through ParseResult.errors.
ERR_INVALID_TYPE = "invalid_type"
ERR_EMPTY = "empty_input"
ERR_TOO_LONG = "too_long"

_CHAR_MAP = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "“": '"',
        "”": '"',
        "–": "-",
        "—": "-",
        "−": "-",  # real minus sign
    }
)

# Irregular forms first, then the generic "n't" rule.
_CONTRACTIONS = [
    (re.compile(r"\bcan't\b"), "cannot"),
    (re.compile(r"\bwon't\b"), "will not"),
    (re.compile(r"\bshan't\b"), "shall not"),
    (re.compile(r"\blet's\b"), "let us"),
    (re.compile(r"\bi'm\b"), "i am"),
    (re.compile(r"\b(what|who|where|how|that|there|here)'s\b"), r"\1 is"),
    (re.compile(r"\b(\w+)n't\b"), r"\1 not"),
]


@dataclass
class Cleaned:
    original: str
    text: str  # cleaned, original case
    lowered: str  # lower case, contractions expanded
    errors: list[str] = field(default_factory=list)

    @property
    def usable(self) -> bool:
        return not self.errors


def clean(raw: object) -> Cleaned:
    """Clean one user message. Never raises."""
    if not isinstance(raw, str):
        return Cleaned(original="", text="", lowered="", errors=[ERR_INVALID_TYPE])

    text = unicodedata.normalize("NFKC", raw).translate(_CHAR_MAP)
    text = "".join(ch if ch.isprintable() else " " for ch in text)
    text = re.sub(r"\s+", " ", text).strip()

    errors: list[str] = []
    if not text:
        errors.append(ERR_EMPTY)
    elif len(text) > MAX_LENGTH:
        errors.append(ERR_TOO_LONG)

    lowered = text.lower()
    for pattern, replacement in _CONTRACTIONS:
        lowered = pattern.sub(replacement, lowered)

    return Cleaned(original=raw, text=text, lowered=lowered, errors=errors)
