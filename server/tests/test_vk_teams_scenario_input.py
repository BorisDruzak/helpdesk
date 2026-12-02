from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from vk_teams.api import VkTeamsEvent
from vk_teams.config import VkTeamsSettings
from vk_teams.conversation import ConversationChat
from vk_teams.identity import PrivateChat
from vk_teams.scenario_chat import catalog_page, unlisted_topic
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


async def test_catalog_lists_categories_and_uses_the_published_fallback(monkeypatch):
    offering = {
        "full_code": "other.general", "guided_scenario_enabled": True,
        "catalog_items": [{"title": "Другая проблема", "entry_point_key": "not_found"}],
    }
    catalog = {
        "services": [{"service_code": "other", "title": "Другое", "offerings": [offering]}],
        "fallback": {"full_code": "other.general", "entry_point_key": "not_found"},
    }
    monkeypatch.setattr("vk_teams.scenario_chat.ServiceCatalogRuntimeResolver.current_catalog_for_requester",
                        AsyncMock(return_value=catalog))
    state = {}
    categories = await catalog_page(None, state, page=0, query="")
    assert categories.actions[0] == ("Другое", "/category 0")
    topics = await catalog_page(None, state, page=0, category="other")
    assert topics.actions[0] == ("Другая проблема", "/topic 0")
    assert topics.actions[-2:] == (("Общий список", "/catalog"), ("Нет моего обращения", "/unlisted"))
    assert await unlisted_topic(None) == ("other.general", "not_found")


async def test_catalog_chat_refines_search_and_keeps_navigation_below_choices(monkeypatch):
    entries = [
        {"title": "Принтер не печатает", "entry_point_key": "print_error",
         "catalog_areas": ["print_scan"], "catalog_symptoms": ["operation_error"]},
        {"title": "Сканер недоступен", "entry_point_key": "scanner",
         "catalog_areas": ["print_scan"], "catalog_symptoms": ["unavailable"]},
        {"title": "Не запускается программа", "entry_point_key": "program",
         "catalog_areas": ["computer"], "catalog_symptoms": ["operation_error"]},
        {"title": "Нет сети", "entry_point_key": "network"},
        {"title": "Нужна новая мышь", "entry_point_key": "mouse"},
    ]
    offering = {"full_code": "workplace.support", "title": "Рабочее оборудование",
                "guided_scenario_enabled": True, "catalog_items": entries}
    category = {"service_code": "workplace", "title": "Рабочее место", "offerings": [offering]}
    questions = [
        {"key": "catalog_area", "label": "Где возникла проблема?", "options": [
            {"value": "print_scan", "label": "Печать и сканирование"},
            {"value": "computer", "label": "Компьютер"},
        ]},
        {"key": "catalog_symptom", "label": "Что происходит?", "options": [
            {"value": "operation_error", "label": "Ошибка при работе"},
            {"value": "unavailable", "label": "Недоступно"},
            {"value": "unknown", "label": "Не могу определить"},
        ]},
    ]
    catalog = {"services": [category], "fallback": {}, "catalog_guide": {"questions": questions}}
    monkeypatch.setattr("vk_teams.scenario_chat.ServiceCatalogRuntimeResolver.current_catalog_for_requester",
                        AsyncMock(return_value=catalog))
    row = SimpleNamespace(state={}, link_id="link", scenario_session_id=None)
    account = SimpleNamespace(user_login="employee", password_login_enabled=True)
    actor = PrivateChat("vk", "chat")
    settings = VkTeamsSettings("123", "https://helpdesk.example.test", "test-value")

    def labels(reply):
        return [[button["text"] for button in buttons] for buttons in reply.keyboard]

    async def chat(text=None, *, choose=None, reply=None):
        callback = next(button["callbackData"] for buttons in reply.keyboard for button in buttons
                        if button["text"] == choose) if choose else None
        return await ConversationChat(None, account, row, settings, None, []).dispatch(
            VkTeamsEvent(1, actor, text=text, callback_data=callback),
        )

    start = await chat("/new")
    assert start.keyboard[0][0]["style"] == "primary"
    assert labels(start)[-2:] == [["Общий список", "Нет моего обращения"], ["Отменить создание"]]
    result = await chat("hf,jxtt j,jheljdfybt")
    assert "Возможно, вы имели в виду" in result.text
    service = await chat(choose="Рабочее оборудование", reply=result)
    assert labels(service)[0] == ["Принтер не печатает"]
    next_page = await chat(choose="Далее →", reply=service)
    assert labels(next_page)[0] == ["Не запускается программа"]
    assert ["← Назад", "Далее →"] in labels(next_page)
    assert len([button for buttons in next_page.keyboard for button in buttons]) == 8
    all_services = await chat(choose="Общий список", reply=next_page)
    options = await chat(choose="Уточнить поиск", reply=all_services)
    area = await chat(choose="Где возникла проблема?", reply=options)
    filtered = await chat(choose="Печать и сканирование", reply=area)
    assert "Печать и сканирование" in filtered.text
    assert {row[0] for row in labels(filtered)[:2]} == {"Принтер не печатает", "Сканер недоступен"}
    options = await chat(choose="Уточнить поиск", reply=filtered)
    symptom = await chat(choose="Что происходит?", reply=options)
    precise = await chat(choose="Ошибка при работе", reply=symptom)
    assert labels(precise)[0] == ["Принтер не печатает"]
    assert all("Сканер недоступен" not in buttons for buttons in labels(precise))
    assert row.scenario_session_id is None
    options = await chat(choose="Уточнить поиск", reply=precise)
    symptom = await chat(choose="Что происходит?", reply=options)
    next_page = await chat(choose="Далее →", reply=symptom)
    unfiltered_symptom = await chat(choose="Не могу определить", reply=next_page)
    assert {row[0] for row in labels(unfiltered_symptom)[:2]} == {"Принтер не печатает", "Сканер недоступен"}
    empty = await chat("несуществующая тема")
    assert "Ничего не найдено" in empty.text
    assert labels(empty)[-2:] == [["Общий список", "Нет моего обращения"], ["Отменить создание"]]
    reset = await chat(choose="Общий список", reply=empty)
    assert labels(reset)[0] == ["Рабочее место"]
    assert "Печать и сканирование" not in reset.text
