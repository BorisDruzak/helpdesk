"""Short, internal operator evidence for automatic Endpoint tool results."""

from app.repos.diagnostics_repo import DiagnosticRepo
from playbooks.catalog_diagnostics import ACTOR_ID, CATALOG_RECIPE_TITLES, CATALOG_SOFTWARE_CHECKS, PERIPHERAL_LABELS


_LABELS = {
    "network_v1": "Сетевой контекст",
    "health_v1": "Состояние компьютера",
    "dns.resolve": "DNS",
    "tcp.connect": "TCP",
    "https.head": "HTTPS",
    "route.get": "Маршрут",
    "printer.list": "Принтеры",
    "service.status": "Служба печати",
    "printer.status": "Состояние принтера",
    "printer.queue.summary": "Очередь печати",
    "software.find": "Программа",
    "peripheral.summary": "Периферия",
}
_SOFTWARE_LABELS = {key: name for steps in CATALOG_SOFTWARE_CHECKS.values() for key, name in steps}
_FAILURES = {
    "endpoint_device_changed": "Привязка рабочего места изменилась.",
    "endpoint_vipnet_target_changed": "IP ресурса ViPNet или разрешённые маршруты изменились до запуска.",
    "endpoint_unavailable": "Endpoint Platform недоступен.",
    "endpoint_result_expired": "Срок хранения результата Endpoint истёк.",
    "device_offline": "Агент вне сети.",
    "endpoint_automatic_check_expired": "Время ожидания результата агента истекло.",
}
_STEP_FAILURES = {
    "dns_not_found": "имя не разрешилось",
    "dns_failed": "ошибка DNS",
    "tcp_timed_out": "время ожидания соединения истекло",
    "tcp_unreachable": "соединение недоступно",
    "network_target_disallowed": "адрес не разрешён политикой агента",
    "route_unreachable": "маршрут недоступен",
    "route_unavailable": "не удалось определить исходный адрес для цели",
    "network_target_denied": "адрес не разрешён политикой агента",
    "https_address_disallowed": "адрес, полученный по DNS, недоступен по политике диагностики",
    "tls_timed_out": "истекло время ожидания TLS",
    "tls_certificate_invalid": "сертификат не прошёл проверку",
    "tls_failed": "ошибка согласования TLS",
    "http_timed_out": "TLS проверен, истекло время ожидания ответа HTTP",
    "http_invalid_response": "TLS проверен, получен некорректный ответ HTTP",
    "http_failed": "TLS проверен, ответ HTTP не получен",
    "printer_list_failed": "не удалось прочитать список",
    "printer_query_failed": "не удалось проверить состояние",
    "printer_queue_failed": "не удалось прочитать очередь",
    "service_query_failed": "не удалось прочитать состояние службы",
    "software_inventory_failed": "не удалось прочитать системную инвентаризацию",
    "peripheral_inventory_failed": "не удалось прочитать инвентарь устройств",
    "peripheral_inventory_unavailable": "системный инвентарь этого класса недоступен",
}
_HTTP_DETAILS = {401: "требуется авторизация", 403: "доступ запрещён", 405: "сайт отклонил HEAD",
                 501: "сайт не поддерживает HEAD"}
_PRINT_SERVICE_STATES = {
    "running": "работает", "stopped": "остановлена", "paused": "приостановлена",
    "failed": "завершилась с ошибкой", "not_found": "отсутствует",
}


def _summarize(run, projection):
    result = projection.safe_result or {}
    if run.request.kind == "context_collection" and projection.status == "succeeded":
        sections = result["sections"]
        if run.request.profile == "network_v1":
            route = "маршрут по умолчанию получен" if sections["default_route"]["gateway"] else "адрес шлюза не получен"
            return "ok", f"Интерфейсов: {len(sections['interfaces'])}. {route.capitalize()}."
        if run.request.profile == "health_v1":
            free = sections["resources"]["free_bytes"] / 2**30
            return "ok", f"Свободно на системном диске: {free:.1f} ГиБ."
    if run.request.kind == "module" and result.get("steps"):
        lines = []
        attention = False
        transport_only = False
        software_observed = []
        recipe = getattr(run.request, "recipe", None)
        for step in result["steps"]:
            fact = step.get("safe_result") or {}
            capability = step["capability"]
            status = step["status"]
            if status == "failed" or fact.get("status") == "failed":
                attention = True
                code = step.get("error_code") or fact.get("error_code")
                text = _STEP_FAILURES.get(code, "проверка вернула ошибку")
            elif not fact:
                attention = True
                text = "проверка не выполнена"
            elif status != "succeeded" or fact.get("status") != "succeeded":
                attention = True
                text = _STEP_FAILURES.get(fact.get("error_code"), "проверка вернула ошибку")
            elif capability == "tcp.connect":
                attention |= not fact["reachable"]
                text = "соединение установлено" if fact["reachable"] else "соединение недоступно"
            elif capability == "dns.resolve":
                attention |= not fact["address_count"]
                text = "имя разрешается" if fact["address_count"] else "адрес не найден"
            elif capability == "route.get":
                transport_only = True
                text = "ОС выбрала исходный адрес. Доступность ресурса проверяется отдельно"
            elif capability == "https.head":
                http_status = fact["http_status"]
                endpoint_root_response = (
                    http_status == 404 and fact.get("tls_verified") is True
                    and getattr(run.request, "module_key", None) == "helpdesk.production.endpoint.https"
                )
                detail = _HTTP_DETAILS.get(http_status)
                if endpoint_root_response:
                    transport_only = True
                    detail = "корневой адрес ответил, состояние сервиса проверяется отдельно через UI_VPN"
                else:
                    attention |= http_status >= 400
                    if 300 <= http_status < 400:
                        detail = "получено перенаправление"
                text = f"TLS проверен, HTTP {http_status}"
                if detail:
                    text += f", {detail}"
            elif capability == "service.status":
                service = fact["service"]
                state = "not_found" if service.get("installed") is False else service["state"]
                attention |= state != "running"
                text = _PRINT_SERVICE_STATES.get(state, "состояние неизвестно")
            elif capability == "printer.list":
                attention |= not fact["printers"]
                text = f"обнаружено {len(fact['printers'])}"
            elif capability == "printer.queue.summary":
                attention |= bool(fact["error_count"] or fact["paused_count"])
                text = (f"заданий {fact['job_count']}, ошибок {fact['error_count']}, "
                        f"приостановлено {fact['paused_count']}")
            elif capability == "software.find":
                found = fact["present"]
                software_observed.append(found)
                text = "запись найдена в системной инвентаризации" if found else "в системной инвентаризации совпадений нет"
            elif capability == "peripheral.summary":
                detected, problems = fact["detected_count"], fact["problem_count"]
                attention |= not detected or bool(problems)
                text = f"обнаружено {detected}"
                if problems is not None:
                    text += f", с ошибками Windows {problems}"
            else:
                text = "получен результат"
            label = _LABELS.get(capability, "Проверка")
            if capability == "route.get" and (target := getattr(run.request, "inputs", {}).get("target_ipv4")):
                label += f" до {target}"
            if capability == "peripheral.summary" and fact.get("kind") in PERIPHERAL_LABELS:
                label = PERIPHERAL_LABELS[fact["kind"]]
            if capability == "software.find" and recipe is not None:
                sequence = step["sequence"]
                if 0 <= sequence < len(recipe.steps):
                    label = _SOFTWARE_LABELS.get(recipe.steps[sequence].step_id, label)
            lines.append(f"{label} — {text}.")
        attention |= bool(software_observed) and not any(software_observed)
        if attention or projection.status != "succeeded":
            return "warning", " ".join(lines)
        return ("info" if transport_only else "ok"), " ".join(lines)
    return "warning", _FAILURES.get(projection.error_code, "Агент не вернул подтверждённый результат проверки.")


async def project_automatic_tool_evidence(session, run, projection, now):
    status, summary = _summarize(run, projection)
    if run.request.kind == "module":
        key = run.request.module_key.removeprefix("helpdesk.staging.").removeprefix("helpdesk.production.")
        label = CATALOG_RECIPE_TITLES.get(key.replace(".", "_"), "Проверка зарегистрированного профиля")
    else:
        label = _LABELS.get(run.request.profile, "Проверка рабочего места")
    await DiagnosticRepo(session).upsert_evidence(
        ticket_id=run.ticket_id, source_type="operation", source_id=run.run_id, provider_id="endpoint_platform",
        capability_id="catalog.scenario_diagnostics", kind="catalog.endpoint_result", domain="support",
        perspective="device", title=f"Endpoint Agent — {label}", summary=summary, status=status,
        observed_at=now, normalized_payload={"operation_id": run.run_id, "status": projection.status},
        created_by=ACTOR_ID,
    )
