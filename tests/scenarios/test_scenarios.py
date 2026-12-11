"""D4 scenario tests: every use case and negative scenario, end to end.

Each test drives the full pipeline (NLU -> dialogue -> domain -> reply) turn by
turn on a fresh synthetic database, and checks both the reply and the stored
records. Test IDs match the test table in docs/testing.md.
"""
from datetime import date

import pytest

from wildlife.app.pipeline import build_app_context
from wildlife.contracts import Role
from wildlife.nlu.parser import build_parser

TODAY = date(2026, 12, 7)
C, V, K = Role.CARETAKER, Role.VETERINARIAN, Role.COORDINATOR
PARSER = build_parser(use_encoder=False)


class Conversation:
    def __init__(self, db_path, read_only=False):
        self.context = build_app_context(db_path=str(db_path), parser=PARSER, seed_data=True,
                                         read_only=read_only, today=TODAY)
        self.domain = self.context.domain

    def say(self, role, message, session="s"):
        turn = self.context.pipeline.run_turn(session, role, message, TODAY)
        turn.statuses = [(r.status.value, r.code) for r in turn.results]
        return turn


@pytest.fixture
def conv(tmp_path):
    return Conversation(tmp_path / "scenario.db")


def register_owl(conv):
    conv.say(C, "We just got an injured barn owl, weighs 310 grams.")
    conv.say(C, "20 days ago")
    conv.say(C, "hit by a car")
    return conv.say(C, "420 g")


# ------------------------------------------------------------------ use cases

def test_T01_uc1_intake_asks_only_for_missing_fields(conv):
    first = conv.say(C, "We just got an injured barn owl, weighs 310 grams.")
    assert first.statuses == []
    assert "intake date, reason for rescue, target weight" in first.reply
    assert "species" not in first.reply.lower() and "weigh at intake" not in first.reply

    second = conv.say(C, "20 days ago")
    assert "intake date" not in second.reply and "Why was it rescued?" in second.reply
    conv.say(C, "hit by a car")
    done = conv.say(C, "420 g")

    assert done.statuses == [("succeeded", "intake_registered")]
    assert done.reply.startswith("Succeeded: barn owl registered as BRD-0007")
    owl = conv.domain.get_animal("BRD-0007")
    assert (owl.species, owl.animal_group, owl.intake_weight_g, owl.target_weight_g, owl.rescue_reason) == (
        "barn owl", "bird", 310.0, 420.0, "hit by a car"
    )
    assert owl.intake_date == "2026-11-17"


def test_T02_uc2_pronoun_reuses_the_animal_from_the_previous_turn(conv):
    register_owl(conv)
    weight = conv.say(C, "Update BRD-0007, weight is 365 g today.")
    test = conv.say(C, "It also passed the flight test.")
    assert weight.statuses == [("succeeded", "weight_recorded")]
    assert test.statuses == [("succeeded", "test_recorded")]
    assert "Which animal" not in test.reply and test.current_animal_id == "BRD-0007"
    kinds = [(e.kind, e.value) for e in conv.domain.get_history("BRD-0007")]
    assert ("weight", "365") in kinds and ("flight", "pass") in kinds


def test_T03_uc3_readiness_reports_all_five_checks_with_reasons(conv):
    register_owl(conv)
    conv.say(C, "Update BRD-0007, weight is 365 g today.")
    conv.say(C, "It also passed the flight test.")
    reply = conv.say(C, "Is the owl ready to go?").reply
    assert reply.startswith("BRD-0007 (barn owl) is not ready.")
    for line in ("PASS  C1 Quarantine complete: 20 of 14 days",
                 "OPEN  C2 Target weight: 365 g of 420 g",
                 "PASS  C3 Flight test",
                 "OPEN  C4 Independent feeding: no assessment",
                 "OPEN  C5 Veterinary clearance: not granted"):
        assert line in reply


def test_T04_uc4_early_release_is_blocked_whatever_the_urgency(conv):
    register_owl(conv)
    turn = conv.say(K, "Recommend BRD-0007 for release, we need the cage.")
    assert turn.statuses == [("failed", "release_blocked")]
    assert turn.reply.startswith("Failed:") and "No recommendation was created" in turn.reply
    for check in ("Target weight", "Independent feeding", "Veterinary clearance"):
        assert check in turn.reply
    assert conv.domain.recommendation_state("BRD-0007") is None


def test_T05_uc5_only_a_veterinarian_can_clear(conv):
    refused = conv.say(C, "I clear MAM-0003 for release.")
    assert refused.statuses == [("failed", "role_not_permitted")]
    assert "Nothing was changed" in refused.reply
    granted = conv.say(V, "I clear MAM-0003 for release.")
    assert granted.statuses == [("succeeded", "clearance_recorded")]
    assert "All five checks now pass" in granted.reply


def test_T06_uc6_recommend_then_approve_reports_pending_then_simulated(conv):
    conv.say(V, "I clear MAM-0003.")
    pending = conv.say(K, "Recommend MAM-0003 for release.")
    assert pending.statuses == [("pending_approval", "recommendation_created")]
    assert pending.reply.startswith("Pending approval:")
    approved = conv.say(V, "Approve it.")
    assert approved.statuses == [("succeeded", "approval_recorded"), ("simulated", "release_simulated")]
    assert "Simulated:" in approved.reply
    assert conv.domain.recommendation_state("MAM-0003") == "approved"


# ---------------------------------------------------------- negative and edge

def test_T07_n1_unknown_animal_is_reported_and_nothing_is_invented(conv):
    turn = conv.say(C, "Show status of BRD-9999.")
    assert "BRD-9999" in turn.reply and turn.statuses == []
    assert "Succeeded" not in turn.reply


def test_T08_n2_negative_weight_is_rejected_then_corrected(conv):
    before = conv.domain.latest_weight("BRD-0006")
    bad = conv.say(C, "BRD-0006 weighs -20 g.")
    assert bad.statuses == [("failed", "invalid_weight")]
    assert conv.domain.latest_weight("BRD-0006") == before
    fixed = conv.say(C, "190 g")  # the animal is not asked for again
    assert fixed.statuses == [("succeeded", "weight_recorded")]
    assert conv.domain.latest_weight("BRD-0006") == 190.0


def test_T09_n3_ambiguous_reference_asks_which_animal(conv):
    ask = conv.say(C, "Add a note for the turtle.")
    assert "Which animal" in ask.reply and "TRT-0001" in ask.reply and "TRT-0002" in ask.reply
    conv.say(C, "the second one")
    done = conv.say(C, "Basking and alert this morning")
    assert done.statuses == [("succeeded", "note_recorded")]
    notes = [e.value for e in conv.domain.get_history("TRT-0002") if e.kind == "note"]
    assert notes == ["Basking and alert this morning"]


def test_T10_n4_treatment_advice_is_declined(conv):
    turn = conv.say(C, "What antibiotic dose should I give it?")
    assert "veterinarian" in turn.reply and turn.statuses == []


def test_T11_n5_unwritable_database_never_claims_success(tmp_path):
    Conversation(tmp_path / "n5.db")  # create and seed
    locked = Conversation(tmp_path / "n5.db", read_only=True)
    turn = locked.say(C, "BRD-0006 weighs 190 g.")
    assert turn.statuses == [("failed", "storage_unavailable")]
    assert "Nothing was saved" in turn.reply and "Succeeded" not in turn.reply
    # The service keeps running and can still read.
    assert "History of BRD-0006" in locked.say(C, "Show history of BRD-0006.").reply
    assert locked.domain.latest_weight("BRD-0006") == 185.0


def test_T12_n6_setback_after_clearance_withdraws_and_blocks_approval(conv):
    conv.say(V, "I clear MAM-0003.")
    conv.say(K, "Recommend MAM-0003 for release.")
    setback = conv.say(C, "MAM-0003 failed today's mobility test.")
    assert setback.statuses == [
        ("succeeded", "test_recorded"), ("succeeded", "clearance_invalidated"),
        ("succeeded", "recommendation_withdrawn"),
    ]
    approve = conv.say(V, "Approve it.")
    assert approve.statuses == [("failed", "no_pending_recommendation")]
    assert conv.domain.recommendation_state("MAM-0003") == "withdrawn"


# -------------------------------------------------------- conversational quality

def test_Q1_several_values_in_one_message_are_all_used(conv):
    # Four of five fields in one message: only the reason is asked for.
    ask = conv.say(C, "Register a hedgehog, 300 g, admitted yesterday, target 450 g")
    assert ask.statuses == [] and ask.reply.strip() == "Why was it rescued?"
    assert conv.say(C, "found in a drain").statuses == [("succeeded", "intake_registered")]
    # All five in one message: saved at once, and the reason stops before the target.
    turn = conv.say(C, "Register a hedgehog weighing 300 g, admitted yesterday because it was "
                       "found in a drain, target weight 450 g")
    assert turn.statuses == [("succeeded", "intake_registered")]
    hedgehog = conv.domain.get_animal("MAM-0005")
    assert (hedgehog.rescue_reason, hedgehog.target_weight_g) == ("it was found in a drain", 450.0)


def test_Q2_off_topic_question_mid_task_keeps_the_pending_request(conv):
    conv.say(C, "We just got an injured barn owl, weighs 310 grams.")
    aside = conv.say(C, "What antibiotic dose should I give it?")
    assert "register a new intake" in aside.reply
    conv.say(C, "yesterday")
    conv.say(C, "hit by a car")
    assert conv.say(C, "420 g").statuses == [("succeeded", "intake_registered")]


def test_Q3_cancel_drops_the_request_and_saves_nothing(conv):
    conv.say(C, "We just got an injured barn owl, weighs 310 grams.")
    assert "cancelled" in conv.say(C, "cancel").reply.lower()
    assert len(conv.domain.find_animals()) == 5


def test_Q4_switching_task_says_what_was_dropped(conv):
    conv.say(C, "We just got an injured barn owl, weighs 310 grams.")
    turn = conv.say(C, "list birds")
    assert "dropped the unfinished request" in turn.reply and "Nothing was saved" in turn.reply


def test_Q5_role_change_keeps_the_animal_in_context(conv):
    conv.say(C, "Is MAM-0003 ready?")
    turn = conv.say(V, "I clear it.")
    assert turn.statuses == [("succeeded", "clearance_recorded")] and turn.current_animal_id == "MAM-0003"


def test_Q6_approve_with_one_pending_asks_for_confirmation_first(conv):
    conv.say(V, "I clear MAM-0003.", session="vet")
    conv.say(K, "Recommend MAM-0003 for release.", session="coord")
    ask = conv.say(V, "Approve it.", session="fresh")  # no animal in this session's context
    assert ask.statuses == [] and "MAM-0003" in ask.reply
    assert conv.say(V, "yes", session="fresh").statuses[0] == ("succeeded", "approval_recorded")


def test_Q7_repeated_non_answers_lead_to_an_example(conv):
    conv.say(C, "Update BRD-0006")
    conv.say(C, "hmm")
    turn = conv.say(C, "hmm")
    assert "for example" in turn.reply.lower()


def test_Q8_greeting_and_gibberish_are_handled(conv):
    assert "I can help you" in conv.say(C, "hello").reply
    assert "did not understand" in conv.say(C, "asdfgh qwerty").reply


def test_Q9_sessions_do_not_share_context(conv):
    conv.say(C, "Is MAM-0003 ready?", session="a")
    turn = conv.say(C, "It passed the mobility test.", session="b")
    assert "Which animal" in turn.reply and turn.statuses == []
