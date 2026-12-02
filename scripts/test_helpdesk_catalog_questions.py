from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "server"))


def printer_definition():
    return {
        "schema_version": 3,
        "title": "Принтеры",
        "scenario_key": "test_printer",
        "service_code": "workplace",
        "offering_full_code": "workplace.test",
        "process_binding": {"request_template_key": "general_request"},
        "entry_block_id": "details",
        "entry_points": [
            {"key": "other", "title": "Другая ошибка", "target_block_id": "details"},
            {"key": "queue", "title": "Задание зависло", "target_block_id": "queue"},
        ],
        "processing": {
            "defaults": {"route": "support", "sla_profile": "ordinary"},
            "routes": {"support": {"title": "Поддержка", "queue_code": "support"}},
            "sla_profiles": {"ordinary": {"title": "Обычный", "first_response_minutes": 60, "resolution_minutes": 120}},
        },
        "blocks": [
            {"id": "queue", "title": "Очередь печати", "kind": "form_page", "transitions": [{"to": "details"}],
             "fields": [{"key": "queue_status", "type": "textarea", "required": True, "label": "Что с заданием?"}]},
            {"id": "details", "title": "Уточнения", "kind": "form_page", "transitions": [{"to": "submit"}],
             "fields": [
                 {"key": "description", "type": "textarea", "required": True, "label": "Опишите сбой"},
                 {"key": "last_worked", "type": "textarea", "required": True, "label": "Когда работало?"},
                 {"key": "printer", "type": "text", "required": True, "label": "Какой принтер?"},
             ]},
            {"id": "submit", "title": "Готово", "kind": "submit_ticket"},
        ],
    }


def test_specialized_answer_replaces_duplicate_question_on_its_own_path():
    from scripts.helpdesk_catalog_questions import FieldEdit, question_counts, rewrite_fields
    from web_api.dto.request_scenario import ScenarioDefinition

    original = printer_definition()
    original["catalog_areas"] = ["printing"]
    original["entry_points"][1]["catalog_symptoms"] = ["queue"]
    before = deepcopy(original)
    edits = (
        FieldEdit("details", "description", hide_with=("queue_status",)),
        FieldEdit("details", "last_worked", remove=True),
        FieldEdit("queue", "queue_status", hint="Укажите также, когда печать работала."),
    )
    candidate, changes = rewrite_fields(original, edits)

    assert original == before
    assert candidate["entry_points"] == original["entry_points"]
    assert candidate["processing"] == original["processing"]
    assert candidate["catalog_areas"] == ["printing"]
    assert {change["path"].split(".")[3] for change in changes} == {
        "order", "description", "last_worked", "queue_status",
    }
    assert question_counts(ScenarioDefinition.model_validate(original)) == {
        "other": {"min": 3, "max": 3}, "queue": {"min": 4, "max": 4},
    }
    assert question_counts(ScenarioDefinition.model_validate(candidate)) == {
        "other": {"min": 2, "max": 2}, "queue": {"min": 2, "max": 2},
    }
    assert rewrite_fields(candidate, edits) == (candidate, [])


@pytest.mark.parametrize("dependency", ["condition", "mapping", "policy", "visibility", "legacy", "document"])
def test_refuses_to_make_consumed_or_richer_question_optional(dependency):
    from scripts.helpdesk_catalog_questions import FieldEdit, rewrite_fields

    original = printer_definition()
    field, extra = original["blocks"][1]["fields"][1], {}
    if dependency == "condition":
        original["blocks"][1]["fields"][0]["required_when"] = {"op": "exists", "source": "answer", "field": "last_worked"}
    elif dependency == "mapping":
        field["process_mapping"] = {"roles": ["routing_field"]}
    elif dependency == "policy":
        extra["policy_fields"] = {"last_worked"}
    elif dependency == "visibility":
        field["required_when"] = {"op": "exists", "source": "answer", "field": "printer"}
    elif dependency == "legacy":
        field["validation"] = {"optional_when_legacy_missing": True}
    elif dependency == "document":
        original["schema_version"] = 4
        original["execution_semantics"] = 3
        field["help_document"] = {"type": "doc"}

    with pytest.raises(ValueError, match="last_worked"):
        rewrite_fields(original, [FieldEdit("details", "last_worked", optional=True)], **extra)


def test_cannot_hide_default_question_with_an_optional_specialized_answer():
    from scripts.helpdesk_catalog_questions import FieldEdit, rewrite_fields

    original = printer_definition()
    original["blocks"][0]["fields"][0]["required"] = False
    with pytest.raises(ValueError, match="queue_status"):
        rewrite_fields(original, [FieldEdit("details", "description", hide_with=("queue_status",))])


def test_submission_keeps_specialized_description_and_accepts_omitted_optional_text():
    from scripts.helpdesk_catalog_questions import FieldEdit, rewrite_fields
    from tickets.request_scenario_runtime import ScenarioInputError, ScenarioRuntime
    from tickets.request_scenario_submission import build_scenario_submission
    from web_api.dto.request_scenario import ScenarioAnswerRequest, ScenarioDefinition

    candidate, _ = rewrite_fields(printer_definition(), (
        FieldEdit("details", "description", hide_with=("queue_status",)),
        FieldEdit("details", "last_worked", optional=True),
    ))
    runtime = ScenarioRuntime(ScenarioDefinition.model_validate(candidate))

    def advance(state, answers):
        return runtime.advance(state, ScenarioAnswerRequest(expected_block_id=state.current_block_id,
                               revision=state.revision, answers=answers))

    with pytest.raises(ScenarioInputError) as missing:
        advance(runtime.initial_state("other"), {"printer": "Рабочий принтер"})
    assert set(missing.value.errors) == {"description"}

    queue = advance(runtime.initial_state("queue"), {"queue_status": "Задание остаётся в очереди"})
    submitted = advance(queue, {"printer": "Рабочий принтер"})
    _, snapshot = build_scenario_submission(runtime.definition, submitted, session_id="test", version_id="test")
    assert snapshot["facts"] == {"queue_status": "Задание остаётся в очереди", "printer": "Рабочий принтер"}


@pytest.mark.asyncio
async def test_publication_requires_admin_and_review_before_connecting():
    from scripts.helpdesk_catalog_questions import update_catalog_questions

    def forbidden_factory():
        raise AssertionError("Database opened before validation")

    with pytest.raises(ValueError, match="admin"):
        await update_catalog_questions(forbidden_factory, SimpleNamespace(is_admin=lambda: False, actor_id="requester"))
    with pytest.raises(ValueError, match="fingerprint"):
        await update_catalog_questions(
            forbidden_factory, SimpleNamespace(is_admin=lambda: True, actor_id="admin"),
            scenario_key="scenario_import_04076e1e003543788a9269bc34a28d50", apply=True,
        )
