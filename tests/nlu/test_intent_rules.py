from datetime import date

import pytest

from wildlife.nlu.parser import Parser

RULES_ONLY = Parser(encoder_factory=None)
TODAY = date(2026, 12, 7)


@pytest.mark.parametrize(
    "text, intent",
    [
        ("We just got an injured barn owl, weighs 310 grams.", "register_intake"),
        ("Update BRD-0007, weight is 365 g today.", "record_observation"),
        ("It also passed the flight test.", "record_observation"),
        ("Is the owl ready to go?", "check_readiness"),
        ("Recommend BRD-0007 for release, we need the cage.", "request_release"),
        ("I clear MAM-0003 for release.", "grant_clearance"),
        ("Approve it.", "approve_release"),
        ("Cancel that.", "cancel"),
        ("What antibiotic dose should I give it?", "out_of_scope"),
    ],
)
def test_use_case_utterances(text, intent):
    assert RULES_ONLY.parse(text, TODAY).intent == intent


def test_question_about_release_is_a_readiness_check_not_a_request():
    assert RULES_ONLY.parse("Can we release the hedgehog yet?", TODAY).intent == "check_readiness"
    assert RULES_ONLY.parse("Release the heron.", TODAY).intent == "request_release"


def test_clearance_question_is_not_a_grant():
    assert RULES_ONLY.parse("Has TRT-0002 been cleared by the vet?", TODAY).intent == "check_readiness"


def test_refusal_wins_over_grant():
    assert RULES_ONLY.parse("I do not clear BRD-0007 yet.", TODAY).intent == "refuse_clearance"


def test_approve_clearance_is_not_a_release_approval():
    assert RULES_ONLY.parse("Approve clearance for the owl", TODAY).intent == "grant_clearance"


def test_medication_note_is_recorded_not_refused():
    r = RULES_ONLY.parse("Note: vet gave antibiotics yesterday", TODAY)
    assert r.intent == "record_observation"


def test_yes_and_no_only_when_the_whole_message_is_a_reply():
    assert RULES_ONLY.parse("Yes please", TODAY).intent == "confirm"
    assert RULES_ONLY.parse("No", TODAY).intent == "deny"
    assert RULES_ONLY.parse("No, I meant BRD-0007", TODAY).intent == "unknown"


@pytest.mark.parametrize("text", ["hello", "Hi!", "good morning", "hey there"])
def test_a_bare_greeting_gets_the_help_reply(text):
    assert RULES_ONLY.parse(text, TODAY).intent == "help"


def test_greeting_inside_a_sentence_is_not_help():
    assert RULES_ONLY.parse("Hi, BRD-0007 weighs 340 g", TODAY).intent == "record_observation"


def test_inferred_observation_has_lower_confidence():
    r = RULES_ONLY.parse("BRD-0007 weighs 340 g.", TODAY)
    assert (r.intent, r.source, r.confidence) == ("record_observation", "rule", 0.8)


def test_unmatched_text_is_unknown_with_no_source():
    r = RULES_ONLY.parse("Purple monkey dishwasher", TODAY)
    assert (r.intent, r.source, r.confidence) == ("unknown", "none", 0.0)


def test_bare_answers_keep_their_entities_and_skip_the_encoder():
    r = RULES_ONLY.parse("420 g", TODAY)
    assert r.intent == "unknown" and r.entities["weight_g"] == 420.0


def test_free_text_reason_is_dropped_from_unrelated_intents():
    r = RULES_ONLY.parse("Recommend BRD-0007 for release because we need the cage", TODAY)
    assert r.intent == "request_release" and "reason" not in r.entities
    r = RULES_ONLY.parse("Register an owl because it hit a window", TODAY)
    assert r.entities["reason"] == "it hit a window"
