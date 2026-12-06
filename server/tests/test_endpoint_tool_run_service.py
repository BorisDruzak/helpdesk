import importlib.util
import pytest

pytestmark = pytest.mark.no_db


def test_context_batch_has_six_distinct_steps_and_partial_is_not_success():
    assert importlib.util.find_spec("app.services.endpoint_tool_run_service") is not None
    from app.services.endpoint_tool_run_service import collection_requests, batch_status
    requests = collection_requests()
    assert len(requests) == 6
    assert {r.profile for r in requests if r.kind == "context_collection"} == {"baseline_v1", "health_v1", "network_v1", "inventory_v1", "session_v1"}
    assert [r.kind for r in requests].count("diagnostic") == 1
    assert batch_status(["succeeded"]*5+["failed"]) == "partial"
    assert batch_status(["succeeded"]*5+["expired"]) == "partial"
    assert batch_status(["succeeded"]*6) == "succeeded"
    assert batch_status(["succeeded"]*5+["create_pending"]) == "running"
    assert batch_status(["failed"]*6) == "failed"


def test_independent_recipes_can_have_a_partial_result():
    from app.services.endpoint_tool_run_service import batch_status
    assert batch_status(["succeeded", "running"]) == "running"
    assert batch_status(["succeeded", "expired"]) == "partial"
    assert batch_status(["failed", "canceled"]) == "failed"


def test_group_request_requires_a_bounded_list_of_recipes():
    from pydantic import ValidationError
    from web_api.dto.endpoint_tools import EndpointToolModuleBatchCreateV1

    selection = {"module_key": "helpdesk.dns", "version": "1.0.0", "inputs": {"target": "example.test"}}
    request = {
        "schema_version": "endpoint_tool_module_batch_create_v1",
        "expected_device_ref": "11111111-1111-4111-8111-111111111111",
        "caller_key": "group",
    }
    assert len(EndpointToolModuleBatchCreateV1.model_validate({**request, "recipes": [selection] * 2}).recipes) == 2
    for count in (0, 1, 7):
        with pytest.raises(ValidationError):
            EndpointToolModuleBatchCreateV1.model_validate({**request, "recipes": [selection] * count})
