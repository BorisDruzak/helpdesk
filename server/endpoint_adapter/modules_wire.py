"""Semantic checks supplement public JSON Schema constraints."""
from datetime import timedelta
import ipaddress
import re

_HOSTNAME = re.compile(r"(?=.{1,253}\Z)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.?\Z")


def _validate_network_fact(value):
    if type(value) is not str or value != value.strip() or len(value) > 253 or "%" in value:
        raise ValueError("invalid network fact")
    try:
        ipaddress.ip_address(value)
    except ValueError:
        if _HOSTNAME.fullmatch(value) is None:
            raise ValueError("network fact must be hostname or IP") from None

try:
    from domain_ports.endpoint_module_contracts_generated import EndpointRecipeModuleSpecV1
except ModuleNotFoundError as error:
    if error.name != "domain_ports":
        raise
    from server.domain_ports.endpoint_module_contracts_generated import EndpointRecipeModuleSpecV1


def validate_delivery_binding(delivery, device_ref, operation_ref, recipe):
    if (str(delivery.operation_id) != operation_ref or str(delivery.device_id) != device_ref
            or recipe is None or len(delivery.steps) != len(recipe.steps)):
        raise ValueError("foreign or incomplete module delivery")
    for index, (fact, step) in enumerate(zip(delivery.steps, recipe.steps, strict=True)):
        if (fact.sequence, fact.step_id, fact.capability) != (index, step.step_id, step.capability):
            raise ValueError("delivery does not match the saved recipe")


def validate_module_projection(projection):
    """Reject contradictory metadata, recipes, lifecycle and safe result facts."""
    if hasattr(projection, "recipe"):
        if projection.recipe is not None:
            recipe = EndpointRecipeModuleSpecV1.model_validate(
                projection.recipe.model_dump() if hasattr(projection.recipe, "model_dump") else projection.recipe)
            if recipe.module_key != projection.module_key:
                raise ValueError("module recipe identity mismatch")
            names = [item.name for item in recipe.inputs]
            steps = [item.step_id for item in recipe.steps]
            if len(names) != len(set(names)) or len(steps) != len(set(steps)):
                raise ValueError("duplicate recipe identifiers")
            for step in recipe.steps:
                if any(binding.kind == "input" and binding.name not in names for binding in step.parameters.values()):
                    raise ValueError("undeclared recipe input")
        elif getattr(projection, "reason_code", None) != "invalid_recipe":
            raise ValueError("missing recipe")
    if hasattr(projection, "availability"):
        if (projection.availability == "available") != (projection.reason_code is None):
            raise ValueError("availability reason mismatch")
    if hasattr(projection, "items"):
        for item in projection.items:
            validate_module_projection(item)
        if hasattr(projection, "schema_version") and projection.schema_version == "endpoint_module_capability_catalog_v1":
            names = [item.capability for item in projection.items]
            if len(names) != len(set(names)):
                raise ValueError("duplicate primitive metadata")
    if hasattr(projection, "parameters") and isinstance(projection.parameters, list):
        names = [item.name for item in projection.parameters]
        if len(names) != len(set(names)):
            raise ValueError("duplicate parameter metadata")
        for descriptor in projection.parameters:
            if descriptor.minimum is not None and descriptor.maximum is not None and descriptor.minimum > descriptor.maximum:
                raise ValueError("contradictory parameter bounds")
    if hasattr(projection, "expected_step_count"):
        if len(projection.steps) != projection.expected_step_count or [item.sequence for item in projection.steps] != list(range(projection.expected_step_count)):
            raise ValueError("incomplete operation step sequence")
        for step in projection.steps:
            if step.safe_result is not None:
                validate_safe_result(step.capability, step.safe_result)
                if step.status not in {"succeeded", "failed"} or step.safe_result.status != step.status:
                    raise ValueError("safe result contradicts step lifecycle")
        if projection.status == "succeeded" and any(step.status != "succeeded" for step in projection.steps):
            raise ValueError("successful parent has incomplete or failed steps")
    return projection


CAPABILITY_RESULT_SCHEMAS = {
    "dns.resolve": "dns_resolve_result_v1", "network.ping": "network_ping_result_v1",
    "tcp.connect": "tcp_connect_result_v1", "route.get": "route_get_result_v1",
    "https.head": "https_head_result_v1",
    "peripheral.summary": "peripheral_summary_result_v1",
    "adapter.list": "adapter_list_result_v1", "system.service_status": "service_status_result_v1",
    "system.resource_snapshot": "system_resource_snapshot_result_v1", "process.list": "process_list_result_v1",
    "process.find": "process_find_result_v1", "service.list": "service_list_result_v1", "service.status": "service_status_v2_result_v1",
    "printer.list": "printer_list_result_v1", "printer.status": "printer_status_result_v1", "printer.queue.summary": "printer_queue_summary_result_v1",
    "software.list": "software_list_result_v1", "software.find": "software_find_result_v1",
    "filesystem.free_space": "filesystem_free_space_result_v1", "filesystem.path_exists": "filesystem_path_exists_result_v1",
    "filesystem.file_metadata": "filesystem_file_metadata_result_v1", "eventlog.query": "eventlog_query_result_v1",
    "eventlog.recent_errors": "eventlog_recent_errors_result_v1",
    "network.service_path": "network_service_path_result_v1",
    "system.resource_series": "system_resource_series_result_v1",
    "eventlog.metadata": "eventlog_metadata_result_v1",
    "printer.queue.inspect": "printer_queue_inspect_result_v1",
}


def validate_result_request(step, recipe_step, inputs):
    """Match reflected facts to the immutable, resolved request, not current UI inputs."""
    if step.capability != recipe_step.capability:
        raise ValueError("result capability mismatch")
    if step.safe_result is None:
        return
    parameters = {key: binding.value if binding.kind == "literal" else inputs[binding.name]
                  for key, binding in recipe_step.parameters.items()}
    payload = step.safe_result.model_dump(mode="json")
    for key in (
        "target", "port", "name", "printer_name", "path_key", "profile",
        "lookback_minutes", "service_key", "kind", "destination_key",
    ):
        if key in parameters and key in payload and payload[key] != parameters[key]:
            raise ValueError("result request mismatch")
    if parameters.get("family") in {"ipv4", "ipv6"}:
        if payload.get("family") is not None and payload["family"] != parameters["family"]:
            raise ValueError("result family mismatch")
        if any(record["family"] != parameters["family"] for record in payload.get("addresses", [])):
            raise ValueError("DNS result family mismatch")
    if "service_key" in parameters and payload.get("service") is not None:
        if payload["service"]["service_key"] != parameters["service_key"]:
            raise ValueError("service result request mismatch")
    if step.capability == "eventlog.metadata":
        result = step.safe_result
        earliest = result.collected_at - timedelta(minutes=parameters["lookback_minutes"])
        # Match the clock-skew allowance of the locked Endpoint Gateway.
        latest = result.collected_at + timedelta(minutes=1)
        if len(result.events) > parameters["max_events"] or any(
            item.severity != parameters["severity"] or not earliest <= item.timestamp <= latest
            for item in result.events
        ):
            raise ValueError("event metadata does not match the requested bounds")
    if "printer_name" in parameters and payload.get("printer") is not None:
        if payload["printer"]["name"] != parameters["printer_name"]:
            raise ValueError("printer result request mismatch")


def validate_safe_result(capability, result):
    if result.schema_version != CAPABILITY_RESULT_SCHEMAS.get(capability):
        raise ValueError("result does not belong to capability")
    payload = result.model_dump(mode="json")
    status = payload.get("status")
    for field in ("target", "canonical_name"):
        if payload.get(field) is not None:
            _validate_network_fact(payload[field])
    partial_process_find = (
        capability == "process.find" and payload["present"] and payload.get("error_code") in {
            "process_find_name_unavailable", "process_find_metrics_unavailable", "process_find_metrics_timed_out",
        }
    )
    if status == "succeeded" and payload.get("error_code") is not None and not partial_process_find:
        raise ValueError("successful result contains an error")
    if status == "failed" and payload.get("error_code") is None:
        raise ValueError("failed result lacks an error")
    if capability == "system.resource_snapshot":
        required = ("uptime_seconds", "cpu_percent", "memory_total_bytes", "memory_available_bytes", "system_drive_free_bytes")
        if status == "succeeded" and any(payload.get(field) is None for field in required):
            raise ValueError("successful resource snapshot lacks facts")
        if payload.get("memory_total_bytes") is not None and payload.get("memory_available_bytes") is not None and payload["memory_available_bytes"] > payload["memory_total_bytes"]:
            raise ValueError("available memory exceeds total memory")
    for count, items in (("address_count", "addresses"), ("adapter_count", "adapters"),
        ("process_count", "processes"), ("service_count", "services"), ("printer_count", "printers"),
        ("software_count", "software"), ("event_count", "events")):
        if count in payload and items in payload and payload[count] != len(payload[items]):
            raise ValueError("result count mismatch")
    if "received" in payload and "transmitted" in payload and payload["received"] > payload["transmitted"]:
        raise ValueError("ping received exceeds transmitted")
    if capability == "network.ping":
        latencies = payload["min_ms"], payload["avg_ms"], payload["max_ms"]
        if payload["reachable"] != (payload["received"] > 0):
            raise ValueError("ping reachability mismatch")
        if payload["received"] == 0 and any(value is not None for value in latencies) or payload["received"] > 0 and any(value is None for value in latencies):
            raise ValueError("ping latency availability mismatch")
        if all(value is not None for value in latencies) and not latencies[0] <= latencies[1] <= latencies[2]:
            raise ValueError("ping latencies are unordered")
    if capability == "tcp.connect" and payload["reachable"] != (payload["latency_ms"] is not None):
        raise ValueError("TCP reachability mismatch")
    if capability == "https.head":
        if status == "succeeded":
            if not payload["tls_verified"] or payload["http_status"] is None:
                raise ValueError("successful HTTPS observation requires verified TLS and HTTP status")
        elif payload["http_status"] is not None or payload["tls_verified"] != payload["error_code"].startswith("http_"):
            raise ValueError("HTTPS observation does not match the failed stage")
    if capability == "route.get":
        fields = "resolved_ip", "source_ip", "family"
        if status == "succeeded":
            if any(payload.get(field) is None for field in fields):
                raise ValueError("route facts missing")
            if ipaddress.ip_address(payload["resolved_ip"]).version != (4 if payload["family"] == "ipv4" else 6):
                raise ValueError("route family mismatch")
        elif any(payload.get(field) is not None for field in (*fields, "interface_name")):
            raise ValueError("failed route contains success facts")
    if capability == "adapter.list":
        adapters = payload["adapters"]
        if payload["up_count"] != sum(item["state"] == "up" for item in adapters) or len({item["name"] for item in adapters}) != len(adapters):
            raise ValueError("adapter aggregate mismatch")
        for adapter in adapters:
            for family, version in (("ipv4_addresses", 4), ("ipv6_addresses", 6)):
                if any(ipaddress.ip_address(address).version != version for address in adapter[family]):
                    raise ValueError("adapter address family mismatch")
    if capability == "process.find" and (payload["present"] != (payload["process_count"] > 0) or payload["process_count"] < len(payload["matches"])):
        raise ValueError("process presence mismatch")
    if capability == "service.status" and status == "succeeded" and payload["service"] is None:
        raise ValueError("successful service result lacks facts")
    if capability == "printer.queue.summary" and any(payload[field] > payload["job_count"] for field in ("printing_count", "queued_count", "paused_count", "error_count")):
        raise ValueError("queue count exceeds total")
    if capability == "software.find" and status == "succeeded" and payload["present"] != bool(payload["matches"]):
        raise ValueError("software presence mismatch")
    if capability == "peripheral.summary":
        source, count, problems = (payload[key] for key in ("source", "detected_count", "problem_count"))
        if status == "succeeded" and (source is None or count is None or
                problems is not None and (source != "windows_pnp" or problems > count)):
            raise ValueError("invalid peripheral count")
        if status == "failed" and any(value is not None for value in (source, count, problems)):
            raise ValueError("failed peripheral summary contains counts")
    if capability == "filesystem.file_metadata" and status == "succeeded" and payload["exists"] and (payload["size"] is None or payload["modified_at"] is None):
        raise ValueError("existing file lacks safe metadata")
    if capability in _WORKSTATION_VALIDATORS:
        _WORKSTATION_VALIDATORS[capability](result)
    for field in ("resolved_ip", "source_ip"):
        if payload.get(field) is not None:
            ipaddress.ip_address(payload[field])
    for record in payload.get("addresses", []):
        address = ipaddress.ip_address(record["address"])
        if record["family"] != ("ipv4" if address.version == 4 else "ipv6"):
            raise ValueError("IP family mismatch")
    return result


def _validate_service_path(result):
    stages = ("dns", "route", "tcp", "tls", "http")
    if tuple(step.stage for step in result.steps) != stages:
        raise ValueError("unexpected service path stage order")
    first_failure = None
    for step in result.steps:
        if (step.status == "skipped") != (first_failure is not None):
            raise ValueError("service stage does not match its dependencies")
        if step.status == "failed":
            first_failure = step.reason
            if first_failure is None or first_failure == "dependency_failed":
                raise ValueError("failed service stage lacks an observation")
        elif step.status == "skipped":
            if step.reason != "dependency_failed" or step.duration_ms:
                raise ValueError("skipped service stage contains observations")
        elif step.reason is not None:
            raise ValueError("successful service stage has a failure reason")
    unobserved = first_failure in {"destination_not_configured", "network_target_denied"}
    expected = (
        ("failed", first_failure, "unknown") if unobserved
        else ("succeeded", None, "unhealthy" if first_failure else "healthy")
    )
    if (result.status, result.error_code, result.outcome) != expected:
        raise ValueError("service path outcome does not match the stages")
    checked, source = result.checked_address, result.route_source_address
    for index, address in enumerate((checked, source)):
        if (address is not None) != (result.steps[index].status == "succeeded"):
            raise ValueError("service path address lacks an observed stage")
        if address is not None and address.family != f"ipv{ipaddress.ip_address(address.address).version}":
            raise ValueError("IP family mismatch")
    if source is not None and (checked is None or source.family != checked.family):
        raise ValueError("route source family does not match the checked address")
    http = result.steps[-1]
    if (result.http_status is not None) != (
        http.status == "succeeded" or http.reason in {"http_redirect", "http_status_unhealthy"}
    ):
        raise ValueError("missing or unexpected HTTP status")
    if result.http_status is not None:
        status = result.http_status
        expected_reason = None if status < 300 else "http_redirect" if status < 400 else "http_status_unhealthy"
        if http.reason != expected_reason:
            raise ValueError("HTTP stage reason does not match its status")


def _validate_resource_series(result):
    for sample in result.samples:
        validate_safe_result("system.resource_snapshot", sample)
    successes = sum(sample.status == "succeeded" for sample in result.samples)
    expected = (
        ("succeeded", "complete", None) if successes == len(result.samples)
        else ("succeeded", "partial", None) if successes
        else ("failed", "unavailable", "resource_series_unavailable")
    )
    if (result.status, result.completeness, result.error_code) != expected:
        raise ValueError("resource series status does not match its samples")
    if result.collected_at != result.samples[0].collected_at:
        raise ValueError("resource series must be dated from the first sample")


def _validate_event_metadata(result):
    unavailable = result.completeness == "unavailable"
    if result.event_count != len(result.events) or (unavailable and result.events):
        raise ValueError("contradictory event metadata")
    if unavailable != (result.status == "failed"):
        raise ValueError("event metadata completeness does not match its status")
    if result.source == "unsupported" and result.error_code != "eventlog_unsupported":
        raise ValueError("unsupported event source lacks its reason")


def _validate_printer_queue(result):
    unavailable = result.completeness == "unavailable"
    if unavailable != (result.status == "failed") or (result.queue_exists is None) != unavailable:
        raise ValueError("queue availability does not match its status")
    if (result.queue_exists is False) != (result.state == "not_found"):
        raise ValueError("queue state does not match its existence")
    counters = result.queued_count, result.held_count
    if result.queue_exists is True and None in counters:
        raise ValueError("observed queue lacks counters")
    if result.queue_exists is not True and (*counters, result.oldest_job_age_seconds) != (None, None, None):
        raise ValueError("unobserved queue contains workload facts")
    if result.completeness == "truncated" and (not result.queue_exists or result.oldest_job_age_seconds is not None):
        raise ValueError("truncated queue contains a complete workload claim")


_WORKSTATION_VALIDATORS = {
    "network.service_path": _validate_service_path,
    "system.resource_series": _validate_resource_series,
    "eventlog.metadata": _validate_event_metadata,
    "printer.queue.inspect": _validate_printer_queue,
}
