"""Additive per-offering availability; no draft definitions in public catalog."""
from dataclasses import dataclass
import re
from typing import Any

from sqlalchemy import select

from app.db.request_scenario_models import RequestStudioCategory, RequestStudioScenario, RequestStudioScenarioVersion
from web_api.dto.request_scenario import ScenarioDefinition


def category_path_is_public(category_id, categories):
    visited = set()
    while category_id:
        category = categories.get(category_id)
        if category_id in visited or len(visited) >= 16 or not category:
            return False
        visibility = category.get("visibility") if isinstance(category, dict) else category.visibility
        lifecycle = category.get("lifecycle_status") if isinstance(category, dict) else category.lifecycle_status
        if visibility != "public" or lifecycle != "published":
            return False
        visited.add(category_id)
        category_id = category.get("parent_id") if isinstance(category, dict) else category.parent_id
    return True


CATALOG_QUESTION_KEYS = ("catalog_area", "catalog_symptom")
CATALOG_OPTION_CODE = re.compile(r"[a-z0-9][a-z0-9_]{0,99}")


def catalog_guide_page(definition):
    key = definition.catalog_guide_entry_key
    entry = next((option for option in definition.entry_points if option.key == key), None)
    if entry is None:
        return None, None
    page = next((block for block in definition.blocks if block.id == entry.target_block_id), None)
    return entry, page if page is not None and page.kind == "form_page" else None


def catalog_guide_questions(page):
    fields = {field.key: field for field in page.fields}
    questions = []
    for key in CATALOG_QUESTION_KEYS:
        field = fields.get(key)
        if field is None or field.type not in {"radio", "select"} or field.visible_when is not None:
            return []
        values = {option.value for option in field.options}
        if (len(values) != len(field.options) or not values - {"unknown"}
                or any(not CATALOG_OPTION_CODE.fullmatch(value) for value in values)):
            return []
        questions.append({
            "key": key, "label": field.label,
            "options": [option.model_dump(mode="json") for option in field.options],
        })
    return questions


def project_catalog_guide(definition, public_entries):
    """Use only the first page of the explicitly designated public entrance."""
    entry, page = catalog_guide_page(definition)
    if page is None or not any(item["entry_point_key"] == entry.key for item in public_entries):
        return None
    questions = catalog_guide_questions(page)
    if not questions:
        return None
    description = next((f.key for f in page.fields if f.key == "problem_details"
                        and f.type in {"text", "textarea"} and f.visible_when is None), None)
    return {
        "offering_full_code": definition.offering_full_code, "entry_point_key": entry.key,
        "questions": questions, "description_field_key": description,
    }


def _facets(owner, entry=None):
    return {key: list(values) for key in ("catalog_areas", "catalog_symptoms")
            if (values := getattr(entry, key, None) or getattr(owner, key))}


@dataclass(frozen=True)
class PublishedCatalogOffering:
    entries: list[dict[str, Any]]
    facets: dict[str, list[str]]
    guide: dict[str, Any] | None = None


async def enabled_guided_offerings(session):
    return set(await published_catalog_entries(session))


def project_catalog_entries(definition, categories, version_id):
    """Only public versioned entrances; legacy omission retains its old route."""
    if not definition.entry_points:
        return []
    return [
        {"key": entry.key, "entry_point_key": entry.key, "title": entry.title,
         "description": entry.description, "category_id": entry.category_id,
         "category_title": (categories[entry.category_id].get("title") if isinstance(categories.get(entry.category_id), dict)
                            else getattr(categories.get(entry.category_id), "title", None)),
         "help_mode": "guided",
         "synonyms": list(entry.synonyms), "scenario_key": definition.scenario_key,
         "version_id": version_id, "target_block_id": entry.target_block_id, **_facets(definition, entry)}
        for entry in definition.entry_points if entry.enabled and entry.visibility == "public"
        and category_path_is_public(entry.category_id, categories)
    ]


async def published_catalog_entries(session):
    return {code: offering.entries for code, offering in (await published_catalog_offerings(session)).items()}


async def published_catalog_offerings(session):
    snapshots = (await session.execute(select(RequestStudioScenario, RequestStudioScenarioVersion).join(
        RequestStudioScenarioVersion, RequestStudioScenario.published_version_id == RequestStudioScenarioVersion.id,
    ).where(RequestStudioScenario.enabled.is_(True), RequestStudioScenario.archived.is_(False),
            RequestStudioScenarioVersion.state == "published"))).all()
    if not snapshots:
        return {}
    categories = {row.id: row for row in (await session.scalars(select(RequestStudioCategory))).all()}
    enabled = {}
    for scenario, version in snapshots:
        try:
            definition = ScenarioDefinition.model_validate(version.definition)
        except ValueError:
            continue  # Malformed snapshots must not advertise an executable route.
        if category_path_is_public(definition.category_id, categories):
            entries = project_catalog_entries(definition, categories, version.id)
            if entries or not definition.entry_points:
                enabled[scenario.offering_full_code] = PublishedCatalogOffering(
                    entries, _facets(definition), project_catalog_guide(definition, entries),
                )
    return enabled
