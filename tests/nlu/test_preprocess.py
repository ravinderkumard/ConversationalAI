import pytest

from wildlife.nlu.preprocess import MAX_LENGTH, clean


def test_collapses_whitespace_and_strips():
    assert clean("  Hello \n\t world  ").text == "Hello world"


def test_curly_quotes_and_contractions_expand_in_lowered_only():
    c = clean("It didn’t pass. Can't fly.")
    assert c.text == "It didn't pass. Can't fly."
    assert c.lowered == "it did not pass. cannot fly."


def test_real_minus_sign_is_kept_so_negative_weights_are_not_hidden():
    assert clean("weighs −20 g").text == "weighs -20 g"


def test_control_characters_become_spaces():
    assert clean("owl\x00status\x07").text == "owl status"


@pytest.mark.parametrize("value", ["", "   ", "\n\t"])
def test_empty_input_is_rejected(value):
    c = clean(value)
    assert c.errors == ["empty_input"] and not c.usable


def test_too_long_input_is_rejected():
    assert clean("a" * (MAX_LENGTH + 1)).errors == ["too_long"]
    assert clean("a" * MAX_LENGTH).usable


@pytest.mark.parametrize("value", [None, 5, ["x"], b"bytes"])
def test_non_text_input_does_not_raise(value):
    assert clean(value).errors == ["invalid_type"]
