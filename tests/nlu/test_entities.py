from datetime import date

import pytest

from wildlife.nlu import preprocess
from wildlife.nlu.entities import extract_entities

TODAY = date(2026, 12, 7)


def ents(text):
    c = preprocess.clean(text)
    return extract_entities(c.lowered, c.text, TODAY)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("status of BRD-0007", "BRD-0007"),
        ("status of brd 7", "BRD-0007"),
        ("status of mam0003", "MAM-0003"),
        ("trt_2 is eating", "TRT-0002"),
    ],
)
def test_animal_id_is_normalised(text, expected):
    assert ents(text)[0]["animal_id"] == expected


def test_two_ids_are_both_reported():
    e, _ = ents("compare BRD-0007 and MAM-0003")
    assert e["animal_id"] == "BRD-0007" and e["animal_ids"] == ["BRD-0007", "MAM-0003"]


def test_id_digits_are_not_read_as_a_weight():
    e, _ = ents("Update BRD-0007, weight is 365 g today.")
    assert e["weight_g"] == 365.0 and e["animal_id"] == "BRD-0007"


@pytest.mark.parametrize(
    "text, grams",
    [("weighs 310 grams", 310.0), ("2.4 kg", 2400.0), ("1,200 g", 1200.0), ("365g", 365.0),
     ("weighs -20 g", -20.0), ("weighs 0 g", 0.0)],
)
def test_weight_units_and_signs(text, grams):
    assert ents(text)[0]["weight_g"] == grams


def test_target_weight_is_kept_apart_from_weight():
    e, _ = ents("We got a barn owl, weighs 310 grams, target 420 g")
    assert e["weight_g"] == 310.0 and e["target_weight_g"] == 420.0


def test_unit_missing_is_read_as_grams_and_flagged():
    e, _ = ents("weight is 365 today")
    assert e["weight_g"] == 365.0 and e["unit_assumed"] is True


def test_two_different_weights_are_not_guessed():
    e, errors = ents("went from 310 g to 365 g")
    assert "weight_g" not in e and e["weight_candidates"] == [310.0, 365.0]
    assert "multiple_weights" in errors


def test_bare_number_answer():
    assert ents("420")[0]["number"] == 420.0
    assert ents("420 g")[0]["weight_g"] == 420.0


@pytest.mark.parametrize(
    "text, iso",
    [("today", "2026-12-07"), ("yesterday", "2026-12-06"),
     ("the day before yesterday", "2026-12-05"), ("3 days ago", "2026-12-04"),
     ("on 3 Dec", "2026-12-03"), ("3rd December 2025", "2025-12-03"),
     ("Dec 3", "2026-12-03"), ("2026-12-01", "2026-12-01"),
     ("03/12/2026", "2026-12-03")],
)
def test_dates(text, iso):
    assert ents(text)[0]["date"] == iso


def test_impossible_date_is_an_error_not_a_guess():
    e, errors = ents("intake on 31 Feb")
    assert "date" not in e and "invalid_date" in errors


def test_future_date_is_extracted_for_the_domain_to_reject():
    assert ents("intake on 2027-01-05")[0]["date"] == "2027-01-05"


@pytest.mark.parametrize(
    "text, species, group",
    [("a barn owl", "barn owl", "bird"), ("the owl", "owl", "bird"), ("two sparrows", "sparrow", "bird"),
     ("a hedgehog", "hedgehog", "mammal"), ("the turtle", "turtle", "turtle"),
     ("a sea turtle", "sea turtle", "turtle")],
)
def test_species_and_group(text, species, group):
    e, _ = ents(text)
    assert e["species"] == species and e["animal_group"] == group


def test_group_word_without_species():
    e, _ = ents("show all the birds")
    assert "species" not in e and e["animal_group"] == "bird"


def test_two_species_are_both_reported():
    e, _ = ents("the owl and the turtle")
    assert e["species_all"] == ["owl", "turtle"]


@pytest.mark.parametrize(
    "text, kind, result",
    [("It passed the flight test", "flight", "pass"),
     ("failed the mobility test", "mobility", "fail"),
     ("passed the swim and mobility test", "swim_mobility", "pass"),
     ("did not pass the flight test", "flight", "fail"),
     ("didn't pass the movement test", "movement", "fail"),
     ("failed to pass the swim test", "swim", "fail")],
)
def test_test_kind_and_result(text, kind, result):
    e, _ = ents(text)
    assert e["test_kind"] == kind and e["test_result"] == result


def test_pass_word_without_a_test_is_not_a_result():
    assert "test_result" not in ents("the vet passed me the form")[0]


@pytest.mark.parametrize(
    "text, value",
    [("is eating on its own now", "independent"), ("feeding independently", "independent"),
     ("is self-feeding", "independent"),
     ("not eating on its own yet", "not_independent"), ("still hand-fed", "not_independent"),
     ("needs help with feeding", "not_independent"), ("cannot eat", "not_independent")],
)
def test_feeding(text, value):
    assert ents(text)[0]["feeding"] == value


def test_adverse_and_reference_flags():
    e, _ = ents("It had a setback")
    assert e["adverse"] is True and e["refers_to_current"] is True


def test_note_and_reason_keep_original_case():
    assert ents("Note: The owl was CALM")[0]["note"] == "The owl was CALM"
    assert ents("Reason is a broken wing.")[0]["reason"] == "a broken wing"
