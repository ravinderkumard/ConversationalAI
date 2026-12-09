"""Multi-turn behaviour: context, clarification and recovery (section 8)."""
from wildlife.contracts import ParseResult, Role

V, K = Role.VETERINARIAN, Role.COORDINATOR


def codes(turn):
    return [r.code for r in turn.results]


def test_intake_never_asks_for_what_was_given(say):
    first = say("We just got an injured barn owl, weighs 310 grams.")
    assert "species" not in first.reply and "intake weight" not in first.reply
    say("today")
    say("hit by a car")
    done = say("420 g")
    assert codes(done) == ["intake_registered"]
    assert done.current_animal_id == "BRD-0007"


def test_intake_several_values_in_one_answer(say):
    say("register a new squirrel")
    say("120 g, yesterday, target 150 g")
    assert codes(say("fell from a nest")) == ["intake_registered"]


def test_intake_rejects_bad_value_and_keeps_the_rest(say):
    say("register a new squirrel")
    assert codes(say("-5 g")) == ["invalid_weight"]
    say("100 g")
    assert codes(say("31 February")) == []
    say("today")
    say("found on a road")
    assert codes(say("140")) == ["intake_registered"]


def test_it_refers_to_the_current_animal(say):
    say("Update BRD-0006, weight is 190 g today.")
    turn = say("It also passed the flight test.")
    assert codes(turn) == ["test_recorded"] and turn.current_animal_id == "BRD-0006"


def test_no_context_asks_which_animal(say):
    assert "Which animal" in say("It passed the flight test.").reply
    assert codes(say("BRD-0006")) == ["test_recorded"]


def test_ambiguous_species_then_choice_then_note(say):
    assert "TRT-0001" in say("Add a note for the turtle.").reply
    say("TRT-0002")
    assert codes(say("seemed hungry")) == ["note_recorded"]


def test_missing_test_result_is_asked(say):
    assert "pass or fail" in say("Record the flight test for BRD-0006").reply
    assert codes(say("passed")) == ["test_recorded"]


def test_two_weights_are_not_guessed(say):
    turn = say("BRD-0006 weight was 180 g, now 190 g")
    assert turn.results == [] and "180 g and 190 g" in turn.reply
    assert codes(say("190 g")) == ["weight_recorded"]


def test_new_request_abandons_the_pending_one_and_says_so(say):
    say("register a new squirrel")
    turn = say("Is MAM-0003 ready?")
    assert "dropped the unfinished request" in turn.reply and "MAM-0003" in turn.reply


def test_example_offered_after_two_unhelpful_answers(say):
    say("register a new squirrel")
    say("banana")
    assert "For example" in say("banana").reply
    assert "Nothing was changed" in say("cancel").reply


def test_help_does_not_lose_the_pending_request(say):
    say("register a new squirrel")
    assert "We were about to" in say("help").reply
    assert "date" in say("100 g").reply.lower()


def test_role_change_discards_pending_but_keeps_animal(say):
    say("record weight for BRD-0006")
    turn = say("190 g", role=V)
    assert turn.results == [] and turn.current_animal_id == "BRD-0006"


def test_role_refused_before_questions_are_asked(say):
    assert codes(say("register a new squirrel", role=K)) == ["role_not_permitted"]


def test_approve_in_new_session_confirms_the_only_pending_one(say):
    say("I clear MAM-0003", role=V)
    say("Recommend MAM-0003 for release", role=K)
    ask = say("Approve it", role=V, session="other")
    assert ask.results == [] and "MAM-0003" in ask.reply
    assert codes(say("yes", role=V, session="other")) == ["approval_recorded", "release_simulated"]


def test_nothing_to_approve(say):
    assert "No release recommendation" in say("Approve it", role=V).reply


def test_sessions_are_independent(say):
    say("Update BRD-0006, weight is 190 g today.", session="a")
    assert "Which animal" in say("It passed the flight test.", session="b").reply


def test_state_survives_a_restart(db_path, today, say):
    from wildlife.app.pipeline import build_app_context
    from wildlife.nlu.parser import build_parser

    say("record weight for BRD-0006")
    restarted = build_app_context(db_path=db_path, parser=build_parser(use_encoder=False),
                                  read_only=False, today=today)
    assert codes(restarted.pipeline.run_turn("s1", Role.CARETAKER, "190 g", today)) == ["weight_recorded"]


def test_encoder_guess_is_confirmed_before_data_changes(context, today):
    manager = context.pipeline.manager
    guess = ParseResult("the squirrel is ready to leave us", "request_release", 0.6, "encoder",
                        {"species": "squirrel", "animal_group": "mammal"})
    outcome = manager.handle(guess, "e", K, today)
    assert outcome.kind == "confirm" and outcome.results == []
    yes = ParseResult("yes", "confirm", 1.0, "rule")
    assert [r.code for r in manager.handle(yes, "e", K, today).results] == ["release_blocked"]


def test_encoder_can_never_say_yes(context, today):
    manager = context.pipeline.manager
    manager.handle(ParseResult("x", "grant_clearance", 0.6, "encoder", {"animal_id": "MAM-0003"}),
                   "e", V, today)
    outcome = manager.handle(ParseResult("hmm fine", "confirm", 0.5, "encoder"), "e", V, today)
    assert outcome.results == []
