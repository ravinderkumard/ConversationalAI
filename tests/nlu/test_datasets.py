"""Guards on the evaluation data, so accuracy numbers stay honest."""
import json
import re
from pathlib import Path

import pytest

from wildlife.nlu.intent_encoder import load_examples

DATA = Path(__file__).parents[1] / "data"
VALID = {
    "register_intake", "record_observation", "check_readiness", "show_history",
    "list_animals", "grant_clearance", "refuse_clearance", "request_release",
    "approve_release", "reject_release", "confirm", "deny", "cancel", "help",
    "out_of_scope", "unknown",
}


def norm(text):
    return re.sub(r"[^a-z0-9 ]", "", text.lower()).strip()


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def test_eval_set_has_at_least_60_utterances_and_valid_labels():
    rows = load("nlu_eval.json")
    assert len(rows) >= 60
    assert {r["intent"] for r in rows} <= VALID
    assert {r["intent"] for r in rows} == VALID  # every intent is tested


@pytest.mark.parametrize("name", ["nlu_eval.json", "nlu_dev.json"])
def test_no_evaluation_sentence_is_also_an_encoder_example(name):
    examples = {norm(s) for sentences in load_examples().values() for s in sentences}
    leaked = [r["text"] for r in load(name) if norm(r["text"]) in examples]
    assert not leaked


def test_eval_and_dev_sets_do_not_overlap():
    dev = {norm(r["text"]) for r in load("nlu_dev.json")}
    assert not [r["text"] for r in load("nlu_eval.json") if norm(r["text"]) in dev]


def test_example_intents_are_valid_and_balanced_enough():
    examples = load_examples()
    assert set(examples) <= VALID
    assert all(len(v) >= 6 for v in examples.values())
