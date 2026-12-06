"""Consumer schemas must bind to Git bytes across Windows/Linux checkouts."""
import hashlib
import json
import subprocess

import pytest
from scripts.generate_endpoint_tool_contracts import (
    DELIVERY_SCHEMA_DIGEST, DELIVERY_SCHEMA_NAMES, FILES, SESSION_SCHEMA_DIGEST, SESSION_SCHEMA_NAMES, render,
)

pytestmark = pytest.mark.no_db


def test_schema_digests_use_committed_bytes_even_with_crlf_checkout(tmp_path):
    provider = tmp_path / "provider"
    provider.mkdir()
    def git(*args):
        return subprocess.check_output(["git", "-C", str(provider), *args])
    git("init", "-q")
    git("config", "user.name", "Contract test")
    git("config", "user.email", "contract-test@example.test")
    git("config", "core.autocrlf", "true")
    folder = provider / "contracts/jsonschema"
    folder.mkdir(parents=True)
    for index, filename in enumerate(FILES):
        schema = {"title": f"Fixture{index}", "type": "object", "properties": {"value": {"type": "string"}},
                  "required": ["value"], "additionalProperties": False}
        (folder / filename).write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8", newline="\r\n")
    components = {
        name: {"title": name, "type": "object", "properties": {"value": {"type": "string"}}}
        for name in (*DELIVERY_SCHEMA_NAMES, *SESSION_SCHEMA_NAMES)
    }
    components[DELIVERY_SCHEMA_NAMES[0]]["properties"]["steps"] = {
        "type": "array", "items": {"$ref": f"#/components/schemas/{DELIVERY_SCHEMA_NAMES[1]}"},
    }
    components[SESSION_SCHEMA_NAMES[0]]["properties"]["browsers"] = {
        "type": "array", "prefixItems": [{"$ref": f"#/components/schemas/{SESSION_SCHEMA_NAMES[3]}"}] * 2,
    }
    openapi = provider / "contracts/openapi/endpoint-platform-v1.yaml"
    openapi.parent.mkdir()
    openapi.write_text(json.dumps({"components": {"schemas": components}}), encoding="utf-8")
    git("add", "--", "contracts")
    git("commit", "-qm", "test: seed canonical schemas")
    original, digests = render(provider)
    assert "steps: list[EndpointDiagnosticDeliveryStepV1]" in original
    assert "browsers: tuple[BrowserDiagnosticObservationV1, BrowserDiagnosticObservationV1]" in original
    openapi.write_text("uncommitted local version", encoding="utf-8")
    assert render(provider) == (original, digests)
    assert len(json.loads(digests)[DELIVERY_SCHEMA_DIGEST]) == 64
    assert len(json.loads(digests)[SESSION_SCHEMA_DIGEST]) == 64
    decoded = json.loads(digests)
    for filename in FILES:
        expected = hashlib.sha256(git("show", "HEAD:contracts/jsonschema/" + filename)).hexdigest()
        assert decoded[filename] == expected
