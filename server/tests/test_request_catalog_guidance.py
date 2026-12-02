"""Catalog guidance uses only the published projection and keeps normal search intact."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from tests.test_request_scenario_entries import entries_graph
from tests.test_service_catalog_search import catalog
from tickets.request_scenario_catalog import project_catalog_entries
from tickets.request_scenario_validation import validate_scenario
from tickets.service_catalog_search import search_public_catalog
from web_api.dto.request_scenario import ScenarioAnswerRequest, ScenarioDefinition

pytestmark = pytest.mark.no_db


def guide_definition():
    raw = entries_graph()
    raw["catalog_guide_entry_key"] = "paper"
    raw["entry_points"][0]["target_block_id"] = "questions"
    fields = [{
        "key": key,
        "type": "radio",
        "label": label,
        "options": [
            {"value": value, "label": value},
            {"value": "unknown", "label": "Не могу определить"},
        ],
    } for key, label, value in [
        ("catalog_area", "Где возникла проблема?", "print_scan"),
        ("catalog_symptom", "Что происходит?", "operation_error"),
    ]]
    questions = next(block for block in raw["blocks"] if block["id"] == "questions")
    questions["fields"].extend(fields + [
        {"key": "problem_details", "type": "textarea", "label": "Опишите проблему"},
    ])
    return raw


def test_published_guide_projects_only_public_questions_and_destination():
    from tickets.request_scenario_catalog import project_catalog_guide

    raw = guide_definition()
    definition = ScenarioDefinition.model_validate(raw)
    entries = project_catalog_entries(definition, {}, "published")
    guide = project_catalog_guide(definition, entries)
    assert guide == {
        "offering_full_code": definition.offering_full_code,
        "entry_point_key": "paper",
        "questions": [{"key": f["key"], "label": f["label"], "options": f["options"]}
                      for f in raw["blocks"][0]["fields"] if f["key"].startswith("catalog_")],
        "description_field_key": "problem_details",
    }
    assert project_catalog_guide(definition, []) is None


def test_invalid_guide_cannot_publish_and_missing_optional_metadata_keeps_legacy_json():
    raw = guide_definition()
    raw["entry_points"][0]["visibility"] = "internal"
    assert "catalog_guide_invalid" in {
        issue.code for issue in validate_scenario(ScenarioDefinition.model_validate(raw))
    }
    legacy = ScenarioDefinition.model_validate(entries_graph()).model_dump(mode="json")
    assert "catalog_guide_entry_key" not in legacy and "catalog_areas" not in legacy
    assert "catalog_areas" not in legacy["entry_points"][0]


def test_catalog_entrance_facets_override_the_same_inherited_facet():
    raw = entries_graph()
    raw["catalog_areas"] = ["computer"]
    raw["catalog_symptoms"] = ["operation_error"]
    raw["entry_points"][0]["catalog_areas"] = ["print_scan"]
    entries = project_catalog_entries(ScenarioDefinition.model_validate(raw), {}, "published")
    assert entries[0]["catalog_areas"] == ["print_scan"]
    assert entries[0]["catalog_symptoms"] == ["operation_error"]
    raw["entry_points"][0]["catalog_areas"] = ["unknown"]
    with pytest.raises(ValidationError):
        ScenarioDefinition.model_validate(raw)


def filtered_catalog():
    payload = catalog(
        ("Принтер не работает", ["Печать сломалась"], ""),
        ("Сканер не работает", [], ""),
    )
    payload["catalog_guide"] = {
        "offering_full_code": "workplace.unknown",
        "entry_point_key": "unknown",
        "questions": [
            {"key": "catalog_area", "options": [{"value": "computer"}, {"value": "print_scan"}]},
            {"key": "catalog_symptom", "options": [{"value": "cannot_open"}, {"value": "operation_error"}]},
        ],
    }
    team = payload["services"][0]["offerings"]
    team[0]["catalog_items"][0].update(catalog_areas=["print_scan"], catalog_symptoms=["operation_error"])
    team[0]["catalog_items"][1].update(catalog_areas=["print_scan"], catalog_symptoms=["cannot_open"])
    team.append({
        "full_code": "workplace.software",
        "title": "Программы",
        "catalog_items": [{
            "title": "Программа не работает", "catalog_areas": ["computer"], "catalog_symptoms": ["operation_error"],
            "entry_point_key": "program",
        }],
    })
    team.append({
        "full_code": "workplace.unknown",
        "title": "Не знаю, в чём проблема",
        "catalog_items": [{
            "title": "Другая проблема", "catalog_areas": ["print_scan"], "catalog_symptoms": ["operation_error"],
            "entry_point_key": "unknown",
        }],
    })
    return payload


def test_keyword_and_question_filters_intersect_before_result_limit():
    payload = filtered_catalog()
    before = deepcopy(payload)
    results = search_public_catalog(payload, "не работает", area="print_scan", symptom="operation_error", limit=1)
    assert [(row["offering_full_code"], row["entry_point_key"]) for row in results["results"]] == [
        ("workplace.print", "0"),
    ]
    assert payload == before
    assert any(row["entry_point_key"] == "program"
               for row in search_public_catalog(payload, "не работает")["results"])


def test_filters_work_without_keywords_and_exclude_the_guide_from_results():
    payload = filtered_catalog()
    area = search_public_catalog(payload, "", area="print_scan")
    assert {row["entry_point_key"] for row in area["results"]} == {"0", "1"}
    assert not search_public_catalog(payload, "", area="injected")["results"]
    assert not search_public_catalog(payload, "не работает", area="print_scan", symptom="sign_in")["results"]


def test_an_offering_name_search_with_filters_goes_to_matching_entrance():
    results = search_public_catalog(filtered_catalog(), "Печать", area="print_scan", symptom="cannot_open")
    assert [row["entry_point_key"] for row in results["results"]] == ["1"]
def test_seed_fills_reviewed_areas_and_preserves_manual_classification():
    from scripts.helpdesk_catalog_guidance import classify_definition

    printer = {
        "scenario_key": "scenario_import_04076e1e003543788a9269bc34a28d50",
        "entry_points": [
            {"key": "no_print", "title": "Принтер не печатает"},
            {"key": "setup", "title": "Настроить принтер", "catalog_symptoms": ["unavailable"]},
        ],
    }
    candidate = classify_definition(printer)
    assert candidate["catalog_areas"] == ["print_scan"]
    assert candidate["entry_points"][0]["catalog_symptoms"] == ["operation_error"]
    assert candidate["entry_points"][1]["catalog_symptoms"] == ["unavailable"]
    assert "catalog_areas" not in printer


def test_seeded_unknown_intake_submits_prefilled_classification_as_answers():
    from scripts.helpdesk_catalog_guidance import build_guide_definition
    from tickets.request_scenario_runtime import ScenarioRuntime
    from tickets.request_scenario_submission import build_scenario_submission

    # Only the approved ordinary queue/SLA path is copied.
    template = {
        "scenario_key": "phase1_business_system",
        "schema_version": 3,
        "process_binding": {"request_template_key": "general_request"},
        "processing": {"routes": {"first_line": {"title": "Первая линия", "queue_code": "general"}},
                       "sla_profiles": {"normal": {"title": "Обычный", "first_response_minutes": 60,
                                                   "resolution_minutes": 480}},
                       "defaults": {"route": "first_line", "sla_profile": "normal"}},
        "blocks": [{"id": "submit", "kind": "submit_ticket", "title": "Отправить"}],
    }
    raw = build_guide_definition(template)
    raw.update(offering_full_code="other.unknown_new")
    raw["process_binding"]["request_template_key"] = "general_request"
    definition = ScenarioDefinition.model_validate(raw)
    assert not validate_scenario(definition)
    runtime = ScenarioRuntime(definition)
    state = runtime.initial_state("undetermined")
    answers = {"catalog_area": "unknown", "catalog_symptom": "operation_error",
               "problem_details": "Появилось предупреждение"}
    state = runtime.advance(state, ScenarioAnswerRequest(
        expected_block_id=state.current_block_id, revision=state.revision, answers=answers,
    ))
    assert state.current_block_id == "submit"
    _, snapshot = build_scenario_submission(definition, state, session_id="test", version_id="test")
    assert snapshot["answers"] == answers
def test_designated_fallback_cannot_end_as_self_service():
    definition = ScenarioDefinition.model_validate(guide_definition())
    assert "catalog_guide_submission_missing" in {item.code for item in validate_scenario(definition)}

@pytest.mark.no_db
@pytest.mark.asyncio
async def test_public_projection_uses_published_category_during_draft_move():
    from tickets.request_scenario_catalog import published_catalog_offerings

    raw = guide_definition()
    draft_category_id = "00000000-0000-0000-0000-000000000001"
    row = SimpleNamespace(category_id=draft_category_id, offering_full_code=raw["offering_full_code"])
    published = SimpleNamespace(definition=raw, id="pinned")
    hidden_draft_category = SimpleNamespace(id=draft_category_id, visibility="internal", lifecycle_status="published")
    session = SimpleNamespace(
        execute=AsyncMock(return_value=SimpleNamespace(all=lambda: [(row, published)])),
        scalars=AsyncMock(return_value=SimpleNamespace(all=lambda: [hidden_draft_category])),
    )
    projection = await published_catalog_offerings(session)
    assert projection[row.offering_full_code].guide["entry_point_key"] == "paper"
def test_only_the_designated_entrance_is_hidden_from_filtered_search():
    payload = filtered_catalog()
    payload["services"][0]["offerings"][-1]["catalog_items"].append({
        "title": "Дополнительная помощь с печатью", "entry_point_key": "more_help",
        "catalog_areas": ["print_scan"], "catalog_symptoms": ["operation_error"],
    })
    area = search_public_catalog(payload, "", area="print_scan")
    assert {row["entry_point_key"] for row in area["results"]} == {"0", "1", "more_help"}

@pytest.mark.asyncio
async def test_catalog_guidance_compares_explicit_database_before_loading_catalog(monkeypatch):
    from scripts import helpdesk_catalog_guidance as guidance

    class Session:
        execute = AsyncMock()
        scalar = AsyncMock(return_value="helpdesk_wrong_database")

        def begin(self):
            return self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return None

    reader = AsyncMock()
    monkeypatch.setattr(guidance, "read_catalog", reader)
    auth = SimpleNamespace(is_admin=lambda: True, actor_id="studio-test")
    with pytest.raises(ValueError, match="Catalog database has changed"):
        await guidance.publish_catalog_guidance(
            Session, auth, expected_database="helpdesk_clean_20261113",
        )
    reader.assert_not_awaited()
