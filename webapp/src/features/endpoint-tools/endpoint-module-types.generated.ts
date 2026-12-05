// Generated from the accepted public module-operation schema. Do not edit.

export type AdapterListResultV1 = {
  readonly "adapter_count": number;
  readonly "adapters"?: ReadonlyArray<AdapterSummaryItemV1>;
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "schema_version": "adapter_list_result_v1";
  readonly "status": "succeeded" | "failed";
  readonly "up_count": number;
};

export type AdapterSummaryItemV1 = {
  readonly "ipv4_addresses"?: ReadonlyArray<string>;
  readonly "ipv6_addresses"?: ReadonlyArray<string>;
  readonly "kind": "ethernet" | "wifi" | "loopback" | "tunnel" | "virtual" | "unknown";
  readonly "mtu": number;
  readonly "name": string;
  readonly "primary": boolean;
  readonly "speed_mbps": number;
  readonly "state": "up" | "down" | "unknown";
};

export type DnsResolveResultV1 = {
  readonly "address_count": number;
  readonly "addresses"?: ReadonlyArray<NetworkAddressV1>;
  readonly "canonical_name"?: string | null;
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "schema_version": "dns_resolve_result_v1";
  readonly "status": "succeeded" | "failed";
  readonly "target": string;
};

export type EventFactV1 = {
  readonly "event_id": number;
  readonly "message_code": string;
  readonly "provider": string;
  readonly "severity": "error" | "warning" | "information";
  readonly "timestamp": string;
};

export type EventMetadataResultV1 = {
  readonly "collected_at": string;
  readonly "completeness": "complete" | "truncated" | "unavailable";
  readonly "error_code"?: "eventlog_access_denied" | "eventlog_source_disabled" | "eventlog_source_unavailable" | "eventlog_query_failed" | "eventlog_timed_out" | "eventlog_unsupported" | null;
  readonly "event_count": number;
  readonly "events": ReadonlyArray<EventFactV1>;
  readonly "profile": "system" | "application" | "print" | "endpoint";
  readonly "schema_version": "eventlog_metadata_result_v1";
  readonly "source": "windows_event_log" | "systemd_journal" | "unsupported";
  readonly "status": "succeeded" | "failed";
};

export type EventQueryResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "event_count": number;
  readonly "events"?: ReadonlyArray<EventFactV1>;
  readonly "schema_version": "eventlog_query_result_v1";
  readonly "status": "succeeded" | "failed";
};

export type FileMetadataResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "exists": boolean;
  readonly "modified_at"?: string | null;
  readonly "path_key": "endpoint_runtime_manifest";
  readonly "schema_version": "filesystem_file_metadata_result_v1";
  readonly "size"?: number | null;
  readonly "status": "succeeded" | "failed";
  readonly "version"?: string | null;
};

export type FreeSpaceResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "schema_version": "filesystem_free_space_result_v1";
  readonly "status": "succeeded" | "failed";
  readonly "volumes"?: ReadonlyArray<VolumeFactV1>;
};

export type HttpsHeadResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: "dns_not_found" | "dns_failed" | "https_address_disallowed" | "tcp_timed_out" | "tcp_unreachable" | "tls_timed_out" | "tls_certificate_invalid" | "tls_failed" | "http_timed_out" | "http_invalid_response" | "http_failed" | null;
  readonly "http_status"?: number | null;
  readonly "schema_version": "https_head_result_v1";
  readonly "status": "succeeded" | "failed";
  readonly "target": string;
  readonly "tls_verified": boolean;
};

export type ModuleOperationStepV1 = {
  readonly "capability": "dns.resolve" | "network.ping" | "tcp.connect" | "network.service_path" | "route.get" | "adapter.list" | "system.service_status" | "system.resource_snapshot" | "process.list" | "process.find" | "service.list" | "service.status" | "printer.list" | "printer.status" | "printer.queue.summary" | "printer.queue.inspect" | "software.list" | "software.find" | "filesystem.free_space" | "filesystem.path_exists" | "filesystem.file_metadata" | "eventlog.query" | "eventlog.recent_errors" | "https.head" | "peripheral.summary" | "eventlog.metadata" | "system.resource_series";
  readonly "error_code"?: string | null;
  readonly "safe_result"?: DnsResolveResultV1 | NetworkPingResultV1 | TcpConnectResultV1 | HttpsHeadResultV1 | PeripheralSummaryResultV1 | NetworkServicePathResultV1 | RouteGetResultV1 | AdapterListResultV1 | endpoint_contracts__read_only_primitives__ServiceStatusResultV1 | SystemResourceSnapshotResultV1 | SystemResourceSeriesResultV1 | ProcessListResultV1 | ProcessFindResultV1 | ServiceListResultV1 | endpoint_contracts__service_printer_primitives__ServiceStatusResultV1 | PrinterListResultV1 | PrinterStatusResultV1 | PrinterQueueSummaryResultV1 | PrinterQueueInspectResultV1 | SoftwareListResultV1 | SoftwareFindResultV1 | FreeSpaceResultV1 | PathExistsResultV1 | FileMetadataResultV1 | EventQueryResultV1 | RecentErrorsResultV1 | EventMetadataResultV1 | null;
  readonly "sequence": number;
  readonly "status": "queued" | "delivered" | "acknowledged" | "running" | "succeeded" | "failed" | "canceled" | "expired";
};

export type NetworkAddressV1 = {
  readonly "address": string;
  readonly "family": "ipv4" | "ipv6";
};

export type NetworkPingResultV1 = {
  readonly "avg_ms"?: number | null;
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "max_ms"?: number | null;
  readonly "min_ms"?: number | null;
  readonly "packet_loss_percent": number;
  readonly "reachable": boolean;
  readonly "received": number;
  readonly "resolved_ip"?: string | null;
  readonly "schema_version": "network_ping_result_v1";
  readonly "status": "succeeded" | "failed";
  readonly "target": string;
  readonly "transmitted": number;
};

export type NetworkServicePathResultV1 = {
  readonly "checked_address"?: NetworkAddressV1 | null;
  readonly "collected_at": string;
  readonly "destination_key": string;
  readonly "error_code"?: "destination_not_configured" | "network_target_denied" | null;
  readonly "http_status"?: number | null;
  readonly "outcome": "healthy" | "unhealthy" | "unknown";
  readonly "route_source_address"?: NetworkAddressV1 | null;
  readonly "schema_version": "network_service_path_result_v1";
  readonly "source": "endpoint_agent";
  readonly "status": "succeeded" | "failed";
  readonly "steps": ReadonlyArray<NetworkServicePathStepV1>;
};

export type NetworkServicePathStepV1 = {
  readonly "collected_at": string;
  readonly "duration_ms": number;
  readonly "reason"?: "destination_not_configured" | "network_target_denied" | "dns_not_found" | "dns_timed_out" | "dns_failed" | "route_unavailable" | "route_timed_out" | "tcp_refused" | "tcp_timed_out" | "tcp_unreachable" | "tls_certificate_untrusted" | "tls_hostname_mismatch" | "tls_certificate_expired" | "tls_timed_out" | "tls_failed" | "http_redirect" | "http_status_unhealthy" | "http_timed_out" | "http_failed" | "dependency_failed" | null;
  readonly "stage": "dns" | "route" | "tcp" | "tls" | "http";
  readonly "status": "succeeded" | "failed" | "skipped";
};

export type PathExistsResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "exists": boolean;
  readonly "kind": "file" | "directory" | "other" | "missing";
  readonly "path_key": "endpoint_install_root" | "endpoint_data_root" | "endpoint_runtime_manifest";
  readonly "schema_version": "filesystem_path_exists_result_v1";
  readonly "status": "succeeded" | "failed";
};

export type PeripheralSummaryResultV1 = {
  readonly "collected_at": string;
  readonly "detected_count"?: number | null;
  readonly "error_code"?: "peripheral_inventory_failed" | "peripheral_inventory_unavailable" | null;
  readonly "kind": "audio" | "camera" | "display" | "imaging" | "usb";
  readonly "problem_count"?: number | null;
  readonly "schema_version": "peripheral_summary_result_v1";
  readonly "source"?: "windows_pnp" | "linux_sysfs" | null;
  readonly "status": "succeeded" | "failed";
};

export type PrinterFactV1 = {
  readonly "default": boolean;
  readonly "driver_name"?: string | null;
  readonly "name": string;
  readonly "port_type": "local" | "network" | "usb" | "virtual" | "unknown";
  readonly "state": "ready" | "offline" | "paused" | "error" | "unknown";
};

export type PrinterListResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "printers"?: ReadonlyArray<PrinterFactV1>;
  readonly "schema_version": "printer_list_result_v1";
  readonly "status": "succeeded" | "failed";
};

export type PrinterQueueInspectResultV1 = {
  readonly "collected_at": string;
  readonly "completeness": "complete" | "truncated" | "unavailable";
  readonly "error_code"?: "print_service_unavailable" | "printer_queue_unsupported" | "printer_queue_access_denied" | "printer_queue_timed_out" | "printer_queue_inspect_failed" | null;
  readonly "held_count"?: number | null;
  readonly "oldest_job_age_seconds"?: number | null;
  readonly "printer_name": string;
  readonly "queue_exists"?: boolean | null;
  readonly "queued_count"?: number | null;
  readonly "schema_version": "printer_queue_inspect_result_v1";
  readonly "source": "windows_spooler" | "cups_ipp" | "unsupported";
  readonly "state": "ready" | "paused" | "offline" | "error" | "unknown" | "not_found";
  readonly "status": "succeeded" | "failed";
};

export type PrinterQueueSummaryResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "error_count": number;
  readonly "job_count": number;
  readonly "oldest_job_age_seconds"?: number | null;
  readonly "paused_count": number;
  readonly "printing_count": number;
  readonly "queued_count": number;
  readonly "schema_version": "printer_queue_summary_result_v1";
  readonly "status": "succeeded" | "failed";
};

export type PrinterStatusResultV1 = {
  readonly "collected_at": string;
  readonly "error": boolean;
  readonly "error_code"?: string | null;
  readonly "exists": boolean;
  readonly "offline": boolean;
  readonly "paused": boolean;
  readonly "schema_version": "printer_status_result_v1";
  readonly "state": "ready" | "offline" | "paused" | "error" | "unknown";
  readonly "status": "succeeded" | "failed";
};

export type ProcessFindResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "matches"?: ReadonlyArray<ProcessSummaryV1>;
  readonly "present": boolean;
  readonly "process_count": number;
  readonly "schema_version": "process_find_result_v1";
  readonly "status": "succeeded" | "failed";
};

export type ProcessListResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "process_count": number;
  readonly "processes"?: ReadonlyArray<ProcessSummaryV1>;
  readonly "schema_version": "process_list_result_v1";
  readonly "status": "succeeded" | "failed";
};

export type ProcessSummaryV1 = {
  readonly "cpu_percent"?: number | null;
  readonly "memory_bytes"?: number | null;
  readonly "name": string;
  readonly "pid": number;
  readonly "state": string;
};

export type RecentErrorsResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "event_count": number;
  readonly "events"?: ReadonlyArray<EventFactV1>;
  readonly "schema_version": "eventlog_recent_errors_result_v1";
  readonly "status": "succeeded" | "failed";
};

export type RouteGetResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "family"?: "ipv4" | "ipv6" | null;
  readonly "interface_name"?: string | null;
  readonly "port": number;
  readonly "resolved_ip"?: string | null;
  readonly "schema_version": "route_get_result_v1";
  readonly "source_ip"?: string | null;
  readonly "status": "succeeded" | "failed";
  readonly "strategy"?: "udp_socket_inference";
  readonly "target": string;
};

export type ServiceFactV1 = {
  readonly "display_name": string;
  readonly "installed": boolean;
  readonly "service_key": "endpoint_agent" | "endpoint_agent_updater" | "print_service";
  readonly "startup_type": "automatic" | "manual" | "disabled" | "unknown";
  readonly "state": "running" | "stopped" | "paused" | "failed" | "not_found" | "unknown";
};

export type ServiceListResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "schema_version": "service_list_result_v1";
  readonly "services"?: ReadonlyArray<ServiceFactV1>;
  readonly "status": "succeeded" | "failed";
};

export type SoftwareFactV1 = {
  readonly "architecture"?: string | null;
  readonly "name": string;
  readonly "publisher"?: string | null;
  readonly "source": "windows_registry" | "alt_rpm";
  readonly "version"?: string | null;
};

export type SoftwareFindResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "matches"?: ReadonlyArray<SoftwareFactV1>;
  readonly "present": boolean;
  readonly "schema_version": "software_find_result_v1";
  readonly "status": "succeeded" | "failed";
};

export type SoftwareListResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "schema_version": "software_list_result_v1";
  readonly "software"?: ReadonlyArray<SoftwareFactV1>;
  readonly "status": "succeeded" | "failed";
};

export type SystemResourceSeriesResultV1 = {
  readonly "collected_at": string;
  readonly "completeness": "complete" | "partial" | "unavailable";
  readonly "error_code"?: "resource_series_unavailable" | null;
  readonly "samples": ReadonlyArray<SystemResourceSnapshotResultV1>;
  readonly "schema_version": "system_resource_series_result_v1";
  readonly "status": "succeeded" | "failed";
};

export type SystemResourceSnapshotResultV1 = {
  readonly "collected_at": string;
  readonly "cpu_percent"?: number | null;
  readonly "error_code"?: string | null;
  readonly "memory_available_bytes"?: number | null;
  readonly "memory_total_bytes"?: number | null;
  readonly "schema_version": "system_resource_snapshot_result_v1";
  readonly "status": "succeeded" | "failed";
  readonly "system_drive_free_bytes"?: number | null;
  readonly "uptime_seconds"?: number | null;
};

export type TcpConnectResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "latency_ms"?: number | null;
  readonly "port": number;
  readonly "reachable": boolean;
  readonly "resolved_ip"?: string | null;
  readonly "schema_version": "tcp_connect_result_v1";
  readonly "status": "succeeded" | "failed";
  readonly "target": string;
};

export type VolumeFactV1 = {
  readonly "filesystem_type": string;
  readonly "free_bytes": number;
  readonly "total_bytes": number;
  readonly "volume_key": string;
};

export type endpoint_contracts__read_only_primitives__ServiceStatusResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "installed": boolean;
  readonly "schema_version": "service_status_result_v1";
  readonly "service_key": "endpoint_agent" | "endpoint_agent_updater";
  readonly "start_mode": "automatic" | "manual" | "disabled" | "unknown";
  readonly "state": "running" | "stopped" | "paused" | "failed" | "not_found" | "unknown";
  readonly "status": "succeeded" | "failed";
};

export type endpoint_contracts__service_printer_primitives__ServiceStatusResultV1 = {
  readonly "collected_at": string;
  readonly "error_code"?: string | null;
  readonly "schema_version": "service_status_v2_result_v1";
  readonly "service"?: ServiceFactV1 | null;
  readonly "status": "succeeded" | "failed";
};

export type ModuleOperationDetailV1 = {
  readonly "completed_at"?: string | null;
  readonly "created_at": string;
  readonly "deadline_at": string;
  readonly "device_id": string;
  readonly "expected_step_count": number;
  readonly "module_key": string;
  readonly "operation_id": string;
  readonly "schema_version": "endpoint_module_operation_v1";
  readonly "status": "queued" | "delivered" | "acknowledged" | "running" | "succeeded" | "failed" | "canceled" | "expired";
  readonly "steps": ReadonlyArray<ModuleOperationStepV1>;
  readonly "version": string;
};

export type EndpointDiagnosticDeliveryStepV1 = {
  readonly "sequence": number;
  readonly "step_id": string;
  readonly "capability": "dns.resolve" | "network.ping" | "tcp.connect" | "network.service_path" | "route.get" | "adapter.list" | "system.service_status" | "system.resource_snapshot" | "process.list" | "process.find" | "service.list" | "service.status" | "printer.list" | "printer.status" | "printer.queue.summary" | "printer.queue.inspect" | "software.list" | "software.find" | "filesystem.free_space" | "filesystem.path_exists" | "filesystem.file_metadata" | "eventlog.query" | "eventlog.recent_errors" | "https.head" | "peripheral.summary" | "eventlog.metadata" | "system.resource_series";
  readonly "command_id": string | null;
  readonly "state": "queued" | "delivered" | "acknowledged" | "running" | "succeeded" | "failed" | "canceled" | "expired";
  readonly "execution": "pending" | "active" | "finished" | "skipped";
  readonly "last_transition_at": string | null;
  readonly "gateway_elapsed_ms": number | null;
  readonly "collection_elapsed_ms"?: number | null;
  readonly "evidence_state": "available" | "unavailable" | "expired";
  readonly "observation": EndpointDiagnosticObservationV1 | null;
  readonly "reason"?: string | null;
};

export type EndpointDiagnosticDeliveryV1 = {
  readonly "schema_version"?: "endpoint_diagnostic_delivery_v1";
  readonly "operation_id": string;
  readonly "device_id": string;
  readonly "observed_at": string;
  readonly "state": "queued" | "delivered" | "acknowledged" | "running" | "succeeded" | "failed" | "canceled" | "expired";
  readonly "last_transition_at": string | null;
  readonly "reason"?: string | null;
  readonly "steps": ReadonlyArray<EndpointDiagnosticDeliveryStepV1>;
};

export type EndpointDiagnosticObservationV1 = {
  readonly "source": "endpoint_agent" | "windows_event_log" | "systemd_journal" | "windows_spooler" | "cups_ipp";
  readonly "collected_at": string;
  readonly "outcome": "positive" | "negative" | "observed" | "unknown";
  readonly "completeness": "complete" | "partial" | "truncated" | "unavailable" | "unknown";
  readonly "reason"?: string | null;
};

export type BrowserDiagnosticObservationV1 = {
  readonly "source"?: "browser_sensor";
  readonly "context"?: "browser";
  readonly "browser_family": "chrome" | "yandex";
  readonly "state": "active" | "closed" | "not_installed" | "unknown";
  readonly "observed_at": string | null;
  readonly "extension_seen_at": string | null;
  readonly "reason"?: "unobserved" | "unavailable" | "stale" | null;
};

export type EndpointDiagnosticPresenceV1 = {
  readonly "schema_version"?: "endpoint_diagnostic_presence_v1";
  readonly "device_id": string;
  readonly "observed_at": string;
  readonly "last_seen_at": string | null;
  readonly "state": "current" | "no_current_session" | "stale" | "unknown";
  readonly "agent_version": string | null;
  readonly "effective_capabilities": ReadonlyArray<string>;
};

export type EndpointDiagnosticSessionV1 = {
  readonly "schema_version"?: "endpoint_diagnostic_session_v1";
  readonly "device_id": string;
  readonly "observed_at": string;
  readonly "service_presence": EndpointDiagnosticPresenceV1;
  readonly "interactive": InteractiveDiagnosticObservationV1;
  readonly "browsers": readonly [BrowserDiagnosticObservationV1, BrowserDiagnosticObservationV1];
};

export type InteractiveDiagnosticObservationV1 = {
  readonly "source"?: "session_v1";
  readonly "context"?: "interactive";
  readonly "state": "present" | "absent" | "unknown";
  readonly "observed_at": string | null;
  readonly "reason"?: "unobserved" | "unavailable" | "stale" | null;
};

export type EndpointPrimitiveResult = NonNullable<ModuleOperationStepV1['safe_result']>;
