import pytest

from vk_teams.scenario_input import input_options, parse_answer


pytestmark = pytest.mark.no_db


def test_picker_answers_only_use_projected_options():
    field = {"type": "device_picker", "options": [{"label": "Компьютер", "value": "pc-1"}]}
    assert input_options(field) == [("Компьютер", "pc-1")]
    assert parse_answer(field, "1") == "pc-1"
    with pytest.raises(ValueError):
        parse_answer(field, "pc-other")


def test_multiple_options_return_typed_values_without_duplicates():
    field = {"type": "multi_select", "options": [{"label": "Один", "value": "a"}, {"label": "Два", "value": "b"}]}
    assert parse_answer(field, "2, 1, 2") == ["b", "a"]
    with pytest.raises(ValueError):
        parse_answer(field, "1, 3")


def test_checkbox_false_and_explicit_unknown_are_distinct():
    field = {"type": "checkbox", "allow_unknown": True}
    assert parse_answer(field, "нет") is False
    assert parse_answer(field, "не знаю") is None
    with pytest.raises(ValueError):
        parse_answer({"type": "checkbox"}, "не знаю")


def test_number_rejects_nonfinite_values_and_accepts_comma():
    assert parse_answer({"type": "number"}, "-2,5") == -2.5
    for invalid in ("nan", "inf", "1e999"):
        with pytest.raises(ValueError):
            parse_answer({"type": "number"}, invalid)
