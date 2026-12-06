"""Recipe inputs must satisfy every bound DTO, never widen literal-only fields."""
import importlib
from datetime import UTC, datetime

import pytest

pytestmark = pytest.mark.no_db


def parameters_module():
    assert importlib.util.find_spec("diagnostics.endpoint_tool_parameters") is not None, "typed tool input validation is required"
    return importlib.import_module("diagnostics.endpoint_tool_parameters")


def catalog():
    # Hand-checked shared timeout bounds and literal-only family.
    return {"items": [
        {"capability": "network.ping", "parameter_schema_version": "network_ping_parameters_v1", "parameters": [
            {"name": "target", "value_type": "string", "allowed_sources": ["input", "literal"]},
            {"name": "count", "value_type": "integer", "allowed_sources": ["input", "literal"], "minimum": 1, "maximum": 5},
            {"name": "timeout_ms", "value_type": "integer", "allowed_sources": ["input", "literal"], "minimum": 100, "maximum": 5000}]},
        {"capability": "tcp.connect", "parameter_schema_version": "tcp_connect_parameters_v1", "parameters": [
            {"name": "target", "value_type": "string", "allowed_sources": ["input", "literal"]},
            {"name": "port", "value_type": "integer", "allowed_sources": ["input", "literal"], "minimum": 1, "maximum": 65535},
            {"name": "timeout_ms", "value_type": "integer", "allowed_sources": ["input", "literal"], "minimum": 100, "maximum": 10000}]},
        {"capability": "dns.resolve", "parameter_schema_version": "dns_resolve_parameters_v1", "parameters": [
            {"name": "target", "value_type": "string", "allowed_sources": ["input", "literal"]},
            {"name": "family", "value_type": "enum", "allowed_sources": ["literal"], "enum_values": ["any", "ipv4", "ipv6"]}]}]}


def recipe():
    return {"schema_version": "endpoint_recipe_module_v1", "module_key": "network.test",
        "supported_platforms": ["windows_amd64"],
        "inputs": [{"name": "target", "value_type": "string"}, {"name": "timeout", "value_type": "integer"}],
        "steps": [
            {"step_id": "ping", "capability": "network.ping", "parameters": {
                "target": {"kind": "input", "name": "target"}, "count": {"kind": "literal", "value": 2},
                "timeout_ms": {"kind": "input", "name": "timeout"}}},
            {"step_id": "tcp", "capability": "tcp.connect", "parameters": {
                "target": {"kind": "input", "name": "target"}, "port": {"kind": "literal", "value": 443},
                "timeout_ms": {"kind": "input", "name": "timeout"}}}]}


def test_shared_input_bounds_intersect():
    tools = parameters_module()
    schema = tools.derive_recipe_inputs(recipe(), catalog())
    timeout = next(item for item in schema.inputs if item.name == "timeout")
    assert (timeout.minimum, timeout.maximum) == (100, 5000)
    assert tools.validate_tool_inputs(schema, {"target": "example.test", "timeout": 5000}).inputs == {"target": "example.test", "timeout": 5000}
    for values in ({"target": "example.test", "timeout": 5001}, {"target": "https://example.test", "timeout": 100},
                   {"target": "example.test", "timeout": True}, {"target": "example.test", "timeout": 100, "shell": "bad"}):
        with pytest.raises(ValueError):
            tools.validate_tool_inputs(schema, values)


def test_conflicting_bounds_block_recipe():
    tools = parameters_module()
    metadata = catalog()
    metadata["items"][1]["parameters"][2]["minimum"] = 6000
    with pytest.raises(ValueError):
        tools.derive_recipe_inputs(recipe(), metadata)


def test_literal_parameter_is_not_input():
    tools = parameters_module()
    dns = {"schema_version": "endpoint_recipe_module_v1", "module_key": "network.dns", "supported_platforms": ["windows_amd64"],
        "inputs": [{"name": "target", "value_type": "string"}], "steps": [{"step_id": "dns", "capability": "dns.resolve",
        "parameters": {"target": {"kind": "input", "name": "target"}, "family": {"kind": "literal", "value": "any"}}}]}
    schema = tools.derive_recipe_inputs(dns, catalog())
    assert [item.name for item in schema.inputs] == ["target"]
    assert schema.fixed_settings[0].value == "any"
    dns["inputs"].append({"name": "family", "value_type": "string"})
    dns["steps"][0]["parameters"]["family"] = {"kind": "input", "name": "family"}
    with pytest.raises(ValueError):
        tools.derive_recipe_inputs(dns, catalog())


def test_unknown_parameter_schema_cannot_enable_execution():
    tools = parameters_module()
    metadata = catalog()
    metadata["items"][0]["parameter_schema_version"] = "network_ping_parameters_v9"
    with pytest.raises(ValueError):
        tools.derive_recipe_inputs(recipe(), metadata)


def test_updater_literal_uses_the_accepted_logical_service_key():
    tools = parameters_module()
    metadata = {"items": [{"capability": "system.service_status", "parameter_schema_version": "service_status_parameters_v1",
        "parameters": [{"name": "service_key", "value_type": "enum", "allowed_sources": ["literal"],
                        "enum_values": ["endpoint_agent", "endpoint_agent_updater"]}]}]}
    service = {"schema_version": "endpoint_recipe_module_v1", "module_key": "service.updater", "inputs": [],
        "supported_platforms": ["windows_amd64"], "steps": [{"step_id": "updater", "capability": "system.service_status",
        "parameters": {"service_key": {"kind": "literal", "value": "endpoint_agent_updater"}}}]}
    assert tools.derive_recipe_inputs(service, metadata).fixed_settings[0].value == "endpoint_agent_updater"


def test_family_input_is_available_when_published_recipe_declares_it():
    tools = parameters_module()
    metadata = catalog()
    metadata["items"][2]["parameters"][1]["allowed_sources"] = ["input", "literal"]
    dns = {"schema_version": "endpoint_recipe_module_v1", "module_key": "network.dns", "supported_platforms": ["windows_amd64"],
        "inputs": [{"name": "target", "value_type": "string"}, {"name": "family", "value_type": "string"}],
        "steps": [{"step_id": "dns", "capability": "dns.resolve", "parameters": {
            "target": {"kind": "input", "name": "target"}, "family": {"kind": "input", "name": "family"}}}]}
    schema = tools.derive_recipe_inputs(dns, metadata)
    assert next(item for item in schema.inputs if item.name == "family").enum_values == ("any", "ipv4", "ipv6")
    assert tools.validate_tool_inputs(schema, {"target": "example.test", "family": "ipv6"}).inputs["family"] == "ipv6"


@pytest.mark.parametrize("shared", [False, True])
def test_software_find_plain_text_constraint_applies_to_shared_inputs(shared):
    tools = parameters_module()
    capabilities = ["software.find", "process.find"] if shared else ["software.find"]
    recipe = {"schema_version":"endpoint_recipe_module_v1","module_key":"software.search","supported_platforms":["windows_amd64"],
        "inputs":[{"name":"query","value_type":"string"}],"steps":[{"step_id":f"s{i}","capability":capability,"parameters":{"name":{"kind":"input","name":"query"}}} for i,capability in enumerate(capabilities)]}
    metadata = {"items":[{"capability":capability,"parameter_schema_version":capability.replace(".","_")+"_parameters_v1",
        "parameters":[{"name":"name","value_type":"string","allowed_sources":["literal","input"]}]} for capability in capabilities]}
    schema = tools.derive_recipe_inputs(recipe,metadata)
    assert tools.validate_tool_inputs(schema,{"query":"Chrome"}).inputs=={"query":"Chrome"}
    with pytest.raises(ValueError):tools.validate_tool_inputs(schema,{"query":"Chrome*"})


def _helpdesk_probe_recipe_and_catalog():
    recipe = {
        "schema_version": "endpoint_recipe_module_v1",
        "module_key": "helpdesk.connectivity.display",
        "supported_platforms": ["windows_amd64"],
        "inputs": [],
        "steps": [
            {"step_id": "helpdesk_https", "capability": "https.head", "parameters": {
                "target": {"kind": "literal", "value": "helpdesk.example.test"},
                "timeout_ms": {"kind": "literal", "value": 5000},
            }},
            {"step_id": "windows_displays", "capability": "peripheral.summary", "parameters": {
                "kind": {"kind": "literal", "value": "display"},
            }},
        ],
    }
    catalog = {"items": [
        {"capability": "https.head", "parameter_schema_version": "https_head_parameters_v1", "parameters": [
            {"name": "target", "value_type": "string", "allowed_sources": ["literal"]},
            {"name": "timeout_ms", "value_type": "integer", "allowed_sources": ["literal"],
             "minimum": 100, "maximum": 5000},
        ]},
        {"capability": "peripheral.summary", "parameter_schema_version": "peripheral_summary_parameters_v1", "parameters": [
            {"name": "kind", "value_type": "enum", "allowed_sources": ["literal"],
             "enum_values": ["audio", "camera", "display", "imaging", "usb"]},
        ]},
    ]}
    return recipe, catalog


@pytest.mark.parametrize("peripheral_kind", ["display", "camera"])
def test_https_and_peripheral_probes_are_fixed_ticket_inputs(peripheral_kind):
    tools = parameters_module()
    recipe, catalog = _helpdesk_probe_recipe_and_catalog()
    recipe["steps"][1]["parameters"]["kind"]["value"] = peripheral_kind
    schema = tools.derive_recipe_inputs(recipe, catalog)
    assert schema.inputs == ()
    assert {item.parameter: item.value for item in schema.fixed_settings} == {
        "target": "helpdesk.example.test", "timeout_ms": 5000, "kind": peripheral_kind,
    }
    assert tools.validate_tool_inputs(schema, {}).inputs == {}
    with pytest.raises(ValueError, match="exactly match"):
        tools.validate_tool_inputs(schema, {"target": "another.example.test"})


@pytest.mark.parametrize("parameter,value,message", [
    ("target", "127.0.0.1", "DNS hostname"),
    ("target", "helpdesk.example.test.", "DNS hostname"),
    ("timeout_ms", 5001, "accepted bounds"),
    ("kind", "unsupported", "accepted enumeration"),
])
def test_helpdesk_probes_reject_out_of_scope_parameters(parameter, value, message):
    tools = parameters_module()
    recipe, catalog = _helpdesk_probe_recipe_and_catalog()
    step = next(item for item in recipe["steps"] if parameter in item["parameters"])
    step["parameters"][parameter]["value"] = value
    with pytest.raises(ValueError, match=message):
        tools.derive_recipe_inputs(recipe, catalog)


def test_service_path_accepts_only_a_configured_destination_key():
    tools = parameters_module()
    recipe, metadata = _helpdesk_probe_recipe_and_catalog()
    recipe["steps"].append({
        "step_id": "service_path",
        "capability": "network.service_path",
        "parameters": {"destination_key": {"kind": "literal", "value": "endpoint_health"}},
    })
    metadata["items"].append({
        "capability": "network.service_path",
        "parameter_schema_version": "network_service_path_parameters_v1",
        "parameters": [{"name": "destination_key", "value_type": "string", "allowed_sources": ["literal"]}],
    })

    schema = tools.derive_recipe_inputs(recipe, metadata)
    assert schema.inputs == ()
    assert {item.parameter for item in schema.fixed_settings} == {
        "target", "timeout_ms", "kind", "destination_key",
    }

    recipe["steps"][-1]["parameters"]["destination_key"]["value"] = "https://endpoint.example.test/"
    with pytest.raises(ValueError, match="configured destination key"):
        tools.derive_recipe_inputs(recipe, metadata)
