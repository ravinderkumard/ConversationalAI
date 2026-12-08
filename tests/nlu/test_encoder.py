"""Encoder logic, tested with a fake encoder so no model download is needed."""
import hashlib
import re

import numpy as np
import pytest

from wildlife.nlu.intent_encoder import EncoderUnavailable, IntentEncoder
from wildlife.nlu.parser import Parser

EXAMPLES = {
    "check_readiness": ["is the owl ready", "what is still missing for release"],
    "list_animals": ["list all animals", "which animals are in care"],
}


def fake_encode(texts):
    """Bag of words hashed into 64 slots: similar word sets give similar vectors."""
    out = np.zeros((len(texts), 64))
    for row, text in enumerate(texts):
        for word in re.findall(r"[a-z]+", text.lower()):
            out[row, int(hashlib.md5(word.encode()).hexdigest(), 16) % 64] += 1
    return out


def make(threshold=0.5):
    return IntentEncoder(EXAMPLES, threshold=threshold, encode_fn=fake_encode)


def test_nearest_example_decides_the_intent():
    intent, score, nearest = make().classify("is the owl ready now")
    assert intent == "check_readiness" and nearest == "is the owl ready" and score > 0.5


def test_below_threshold_gives_no_intent_but_still_reports_the_score():
    intent, score, _ = make(threshold=0.99).classify("is the owl ready now")
    assert intent is None and 0 < score < 0.99


def test_scores_by_intent_lists_every_intent():
    assert set(make().scores_by_intent("list animals")) == set(EXAMPLES)


def test_parser_uses_encoder_only_when_rules_do_not_match():
    parser = Parser(encoder_factory=make)
    # no rule keyword here, so the encoder answers
    r = parser.parse("all animals care")
    assert (r.intent, r.source) == ("list_animals", "encoder")
    # rule matches first, encoder is not consulted
    assert parser.parse("Cancel that").source == "rule"


def test_parser_survives_a_missing_model_and_reports_it_once():
    calls = []

    def broken():
        calls.append(1)
        raise EncoderUnavailable("no model")

    parser = Parser(encoder_factory=broken)
    first = parser.parse("something rules cannot place at all today")
    second = parser.parse("another message nobody can place either")
    assert first.intent == second.intent == "unknown"
    assert first.errors == ["encoder_unavailable"]
    assert len(calls) == 1
    status = parser.encoder_status()
    assert status["enabled"] and not status["available"] and "no model" in status["error"]


def test_parse_never_raises_on_bad_input():
    parser = Parser(encoder_factory=None)
    for value in (None, 7, "", "   ", "x" * 1000):
        assert parser.parse(value).intent == "unknown"
