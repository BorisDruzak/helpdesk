import type { ReactNode } from "react";
import type { EndpointContextSnapshot } from "../admin/endpoint-context-types";
import type { EndpointDiagnosticDeliveryV1, EndpointPrimitiveResult } from "./endpoint-module-types.generated";
import { fixedValue } from "./tool-inputs";
import { ObservationAge } from "./observation-age";
import { STATUS_LABELS,activeStatus,processSearchIncomplete,reasonText,type ToolRun } from "./types";
type Fact=readonly [string,ReactNode];
const state=(value:string|null|undefined)=>({running:"Работает",stopped:"Остановлено",paused:"Приостановлено",failed:"Ошибка",not_found:"Не найдено",unknown:"Неизвестно",up:"Подключён",down:"Отключён",automatic:"Автоматически",manual:"Вручную",disabled:"Отключено",ready:"Готов",offline:"Не в сети",error:"Ошибка",missing:"Отсутствует"} as Record<string,string>)[value??""]??value??"Нет данных";
const yes=(value:boolean)=>value?"Да":"Нет";
const bytes=(value:number|null|undefined)=>value==null?"Нет данных":`${(value/1024**3).toLocaleString("ru-RU",{maximumFractionDigits:2})} ГБ`;
const date=(value:string|null|undefined)=>value && !Number.isNaN(Date.parse(value))?new Date(value).toLocaleString("ru-RU"):"Нет данных";
const completeness = (value: string) => ({
  complete: "Полные данные",
  partial: "Частичные данные",
  truncated: "Показана часть данных",
  unavailable: "Сбор недоступен",
} as const)[value as "complete" | "partial" | "truncated" | "unavailable"];
const pathStage = { dns: "DNS", route: "Маршрут", tcp: "TCP", tls: "TLS", http: "HTTP" } as const;
const pathState = { succeeded: "Пройдено", failed: "Сбой", skipped: "Пропущено" } as const;
const resultReasons: Readonly<Record<string, string>> = {
  destination_not_configured: "Назначение не настроено на ПК",
  network_target_denied: "Назначение запрещено сетевой политикой",
  dns_not_found: "Нет ответа DNS",
  dns_timed_out: "Истекло время ожидания DNS",
  dns_failed: "Ошибка разрешения имени",
  route_unavailable: "Маршрут недоступен",
  route_timed_out: "Истекло время проверки маршрута",
  tcp_refused: "Порт отклонил соединение",
  tcp_timed_out: "Истекло время подключения TCP",
  tcp_unreachable: "TCP-соединение недоступно",
  tls_certificate_untrusted: "Сертификат не доверен",
  tls_hostname_mismatch: "Имя сервиса не совпадает с сертификатом",
  tls_certificate_expired: "Срок сертификата истёк",
  tls_timed_out: "Истекло время проверки TLS",
  tls_failed: "Ошибка TLS",
  http_redirect: "Сервис вернул перенаправление",
  http_status_unhealthy: "Сервис вернул ошибку HTTP",
  http_timed_out: "Истекло время ожидания HTTP",
  http_failed: "Ошибка HTTP",
  dependency_failed: "Предыдущий этап завершился сбоем",
  resource_series_unavailable: "Замеры ресурсов недоступны",
  process_find_failed: "Ошибка поиска процессов",
  process_find_access_denied: "Доступ к списку процессов запрещён",
  process_find_timed_out: "Истекло время поиска процессов",
  process_find_name_unavailable: "Не удалось прочитать имя одного или нескольких процессов",
  process_find_metrics_unavailable: "Часть метрик процессов недоступна",
  process_find_metrics_access_denied: "Доступ к метрикам процесса запрещён",
  process_find_metrics_timed_out: "Истекло время сбора метрик процессов",
  print_service_unavailable: "Служба печати недоступна",
  printer_queue_unsupported: "Очередь печати не поддерживается",
  printer_queue_access_denied: "Доступ к очереди печати запрещён",
  printer_queue_timed_out: "Истекло время чтения очереди",
  printer_queue_inspect_failed: "Ошибка чтения очереди печати",
  eventlog_access_denied: "Доступ к журналу запрещён",
  eventlog_unsupported: "Журнал недоступен на этой платформе",
  eventlog_timed_out: "Истекло время чтения журнала",
};
const resultReason = (code: string) => resultReasons[code] ?? reasonText(code);

export function ResultFacts({rows}:{rows:readonly Fact[]}) {return <dl className="grid min-w-0 gap-3">{rows.map(([label,value],i)=><div className="min-w-0 rounded-lg bg-surface-subtle p-3" key={`${label}:${i}`}><dt className="text-xs text-slate-500">{label}</dt><dd className="mt-1 whitespace-pre-wrap break-words text-sm text-slate-900">{value??"Нет данных"}</dd></div>)}</dl>;}
export function primitiveFacts(r:EndpointPrimitiveResult):Fact[] {
  switch(r.schema_version) {
    case "dns_resolve_result_v1":return [["Адрес",r.target],["Каноническое имя",r.canonical_name],["Найденные адреса",r.addresses?.length?r.addresses.map(a=>`${a.address} · ${fixedValue(a.family)}`).join("\n"):"Список пуст"]];
    case "network_ping_result_v1":return [["Адрес",r.target],["IP-адрес",r.resolved_ip],["Узел отвечает",yes(r.reachable)],["Отправлено / получено",`${r.transmitted} / ${r.received}`],["Потери пакетов",`${r.packet_loss_percent}%`],["Задержка мин. / сред. / макс., мс",[r.min_ms,r.avg_ms,r.max_ms].map(v=>v??"Нет данных").join(" / ")]];
    case "tcp_connect_result_v1":return [["Адрес",r.target],["Порт",r.port],["IP-адрес",r.resolved_ip],["Соединение установлено",yes(r.reachable)],["Задержка, мс",r.latency_ms]];
    case "https_head_result_v1":return [["Адрес",r.target],["TLS проверен",yes(r.tls_verified)],["Код HTTP",r.http_status]];
    case "route_get_result_v1":return [["Адрес",r.target],["Порт",r.port],["IP-адрес",r.resolved_ip],["Исходный адрес",r.source_ip],["Интерфейс",r.interface_name],["Метод","Определение через UDP-сокет"]];
    case "adapter_list_result_v1":return [["Всего / подключено",`${r.adapter_count} / ${r.up_count}`],...(r.adapters??[]).map(a=>[a.name,`${state(a.state)} · ${a.ipv4_addresses?.join(", ")||"Нет IPv4"} · ${a.ipv6_addresses?.join(", ")||"Нет IPv6"} · ${a.speed_mbps} Мбит/с`] as Fact)];
    case "service_status_result_v1":return [["Служба",fixedValue(r.service_key)],["Установлена",yes(r.installed)],["Состояние",state(r.state)],["Запуск",state(r.start_mode)]];
    case "system_resource_snapshot_result_v1":return [["Давность наблюдения",<ObservationAge key="age" collectedAt={r.collected_at}/>],["Время работы, сек",r.uptime_seconds],["CPU, %",r.cpu_percent],["Память всего",bytes(r.memory_total_bytes)],["Память доступна",bytes(r.memory_available_bytes)],["Свободно на системном диске",bytes(r.system_drive_free_bytes)]];
    case "process_list_result_v1":return [["Процессов",r.process_count],...(r.processes??[]).map(p=>[`${p.name} · PID ${p.pid}`,`${state(p.state)} · CPU ${p.cpu_percent??"Нет данных"}% · ${bytes(p.memory_bytes)}`] as Fact)];
    case "process_find_result_v1": {
      const incomplete = processSearchIncomplete(r);
      const count = incomplete
        ? r.process_count > 0 ? `Не менее ${r.process_count}` : "Не удалось установить"
        : r.process_count;
      const coverage = incomplete ? (r.process_count > 0 ? "partial" : "unavailable") : "complete";
      const facts: Fact[] = [
        ["Найден", incomplete ? "Не удалось установить" : yes(r.present)],
        ["Совпадений", count],
        ["Полнота поиска", completeness(coverage)],
      ];
      if (r.error_code) facts.push(["Причина", resultReason(r.error_code)]);
      return [...facts, ...(r.matches ?? []).map((p): Fact => [
        `${p.name} · PID ${p.pid}`, `${state(p.state)} · ${bytes(p.memory_bytes)}`,
      ])];
    }
    case "service_list_result_v1":return (r.services??[]).length?(r.services??[]).map(s=>[s.display_name,`${state(s.state)} · ${state(s.startup_type)} · Установлена: ${yes(s.installed)}`] as Fact):[["Службы","Список пуст"]];
    case "service_status_v2_result_v1":return r.service?[["Служба",r.service.display_name],["Установлена",yes(r.service.installed)],["Состояние",state(r.service.state)],["Запуск",state(r.service.startup_type)]]:[["Служба","Нет данных"]];
    case "printer_list_result_v1":return (r.printers??[]).length?(r.printers??[]).map(p=>[p.name,`${state(p.state)} · ${p.driver_name??"Нет данных о драйвере"}${p.default?" · По умолчанию":""}`] as Fact):[["Принтеры","Список пуст"]];
    case "printer_status_result_v1":return [["Принтер существует",yes(r.exists)],["Состояние",state(r.state)],["Не в сети",yes(r.offline)],["Приостановлен",yes(r.paused)],["Ошибка",yes(r.error)]];
    case "printer_queue_summary_result_v1":return [["Заданий",r.job_count],["В очереди",r.queued_count],["Печатается",r.printing_count],["Приостановлено",r.paused_count],["С ошибкой",r.error_count],["Самое старое задание, сек",r.oldest_job_age_seconds]];
    case "software_list_result_v1":return (r.software??[]).length?(r.software??[]).map(s=>[s.name,`${s.version??"Нет версии"} · ${s.publisher??"Издатель не указан"}`] as Fact):[["Программы","Список пуст"]];
    case "software_find_result_v1":return [["Программа найдена",r.status === "failed" ? "Не удалось установить" : yes(r.present)],...(r.matches??[]).map(s=>[s.name,`${s.version??"Нет версии"} · ${s.publisher??"Издатель не указан"}`] as Fact)];
    case "peripheral_summary_result_v1": {
      const label = {
        audio: "Аудиоустройства", camera: "Видеоустройства", display: "Дисплеи",
        imaging: "Устройства обработки изображений", usb: "USB-устройства",
      }[r.kind];
      const facts: Fact[] = [["Класс устройств", label], ["Обнаружено", r.detected_count]];
      if (r.problem_count != null) facts.push(["С ошибками Windows", r.problem_count]);
      return facts;
    }
    case "filesystem_free_space_result_v1":return (r.volumes??[]).length?(r.volumes??[]).map(v=>[v.volume_key,`Свободно ${bytes(v.free_bytes)} из ${bytes(v.total_bytes)} · ${v.filesystem_type}`] as Fact):[["Диски","Список пуст"]];
    case "filesystem_path_exists_result_v1":return [["Расположение",fixedValue(r.path_key)],["Существует",yes(r.exists)],["Тип",state(r.kind)]];
    case "filesystem_file_metadata_result_v1":return [["Расположение",fixedValue(r.path_key)],["Существует",yes(r.exists)],["Размер, байт",r.size],["Изменён",date(r.modified_at)],["Версия",r.version]];
    case "eventlog_query_result_v1":case "eventlog_recent_errors_result_v1":return [["Событий",r.event_count],...(r.events??[]).map(e=>[`${e.provider} · ${e.event_id}`,`${fixedValue(e.severity)} · ${date(e.timestamp)} · ${e.message_code}`] as Fact)];
    case "network_service_path_result_v1":
      return [
        ["Назначение", r.destination_key],
        ["Доступность сервиса", { healthy: "Доступен", unhealthy: "Обнаружен сбой", unknown: "Не определена" }[r.outcome]],
        ["Проверенный IP-адрес", r.checked_address?.address], ["Исходный IP-адрес", r.route_source_address?.address],
        ["Ответ HTTP", r.http_status],
        ...r.steps.map(step => [pathStage[step.stage], [
          pathState[step.status], step.status === "skipped" ? null : `${step.duration_ms} мс`,
          step.reason ? resultReason(step.reason) : null,
        ].filter(Boolean).join(" · ")] as Fact),
      ];
    case "system_resource_series_result_v1":
      return [
        ["Полнота", completeness(r.completeness)],
        ...r.samples.map((sample, index) => {
          const metrics = sample.status === "failed" ? "Данные недоступны"
            : `CPU ${sample.cpu_percent}% · Память доступна ${bytes(sample.memory_available_bytes)} · Свободно на диске ${bytes(sample.system_drive_free_bytes)}`;
          return [`Замер ${index + 1} · ${date(sample.collected_at)}`, <>
            {metrics}
            <span className="mt-1 block text-xs text-slate-500">
              Давность наблюдения · <ObservationAge collectedAt={sample.collected_at} />
            </span>
          </>] as Fact;
        }),
      ];
    case "eventlog_metadata_result_v1":
      return [
        ["Источник", { windows_event_log: "Журнал Windows", systemd_journal: "Журнал systemd", unsupported: "Недоступен" }[r.source]],
        ["Полнота", completeness(r.completeness)], ["Событий", r.event_count],
        ...(r.error_code ? [["Причина", resultReason(r.error_code)] as Fact] : []),
        ...r.events.map(event => [`${event.provider} · ${event.event_id}`,
          `${fixedValue(event.severity)} · ${date(event.timestamp)} · ${event.message_code}`] as Fact),
      ];
    case "printer_queue_inspect_result_v1":
      return [
        ["Очередь", r.printer_name], ["Состояние", state(r.state)], ["Полнота", completeness(r.completeness)],
        ["В очереди", r.queued_count], ["Приостановлено", r.held_count],
        ["Самое старое задание, сек", r.oldest_job_age_seconds],
        ...(r.error_code ? [["Причина", resultReason(r.error_code)] as Fact] : []),
      ];
    default:return [["Формат","Результат не поддерживается"]];
  }
}
function contextFacts(snapshot:EndpointContextSnapshot):Fact[] {
  const s=snapshot.sections;
  switch(snapshot.profile) {
    case "baseline_v1": {const v=snapshot.sections;return [["ОС",v.system.distribution],["Модель",v.hardware.model],["CPU",v.hardware.cpu_model],["Память",bytes(v.hardware.memory_bytes)],["Диски",v.storage.map(d=>`${d.model} · ${bytes(d.size_bytes)}`).join("\n")||"Список пуст"],["Программы",v.software.map(x=>`${x.name} ${x.version}`).join("\n")||"Список пуст"]];}
    case "inventory_v1": {const v=snapshot.sections;return [["Устройство",v.system.hostname],["ОС",[v.system.os_name,v.system.os_version].filter(Boolean).join(" ")],["Модель",v.hardware.model],["CPU",v.hardware.cpu_model],["Память",bytes(v.memory.total_bytes)],["Сетевые интерфейсы",v.interfaces.map(x=>`${x.name} · ${[...x.ipv4,...x.ipv6].join(", ")}`).join("\n")||"Список пуст"]];}
    case "health_v1": {const v=snapshot.sections;return [["Давность наблюдения",<ObservationAge key="age" collectedAt={snapshot.collected_at}/>],["Время работы, сек",v.resources.uptime_seconds],["Нагрузка за минуту",v.resources.load_1m],["Свободно на диске",bytes(v.resources.free_bytes)],...v.services.map(x=>[x.name,state(x.status)] as Fact)];}
    case "network_v1": {const v=snapshot.sections;return [["Маршрут по умолчанию",v.default_route.gateway],["Интерфейс маршрута",v.default_route.interface],["Интерфейсы",v.interfaces.map(x=>`${x.name} · ${x.addresses.join(", ")}`).join("\n")||"Список пуст"]];}
    case "session_v1":return [["Пользователь",snapshot.sections.current_user_login],["Интерактивный сеанс",yes(snapshot.sections.interactive_session_present)]];
    default:void s;return [];
  }
}
const deliveryExecution = {
  pending: "Ожидает отправки", active: "В работе", finished: "Завершён", skipped: "Пропущен",
} as const;
const deliveryOutcome = {
  positive: "Положительный", negative: "Отрицательный", observed: "Наблюдение получено", unknown: "Не определён",
} as const;
const deliverySource = {
  endpoint_agent: "Агент Endpoint", windows_event_log: "Журнал Windows", systemd_journal: "Журнал systemd",
  windows_spooler: "Служба печати Windows", cups_ipp: "CUPS",
} as const;

const incompleteProcessSearchReasons = new Set([
  "process_find_failed", "process_find_access_denied", "process_find_timed_out", "process_find_name_unavailable",
]);

function observedDeliveryOutcome(step: EndpointDiagnosticDeliveryV1["steps"][number]) {
  const observation = step.observation;
  if (!observation) return null;
  if (step.capability === "process.find" && incompleteProcessSearchReasons.has(observation.reason ?? "")) {
    return deliveryOutcome.unknown;
  }
  return deliveryOutcome[observation.outcome];
}

function ModuleDelivery({delivery, runId, historical}: {delivery: EndpointDiagnosticDeliveryV1; runId: string; historical: boolean}) {
  return <section aria-label="Доставка Endpoint" className="min-w-0 space-y-3 rounded-xl border border-border p-3">
    <h4 className="text-sm font-semibold">Доставка Endpoint</h4>
    <dl className="space-y-1 break-all text-xs text-slate-600">
      <div><dt className="inline">Запуск Helpdesk: </dt><dd className="inline">{runId}</dd></div>
      <div><dt className="inline">Операция Endpoint: </dt><dd className="inline">{delivery.operation_id}</dd></div>
      <div><dt className="inline">{historical ? "Предыдущий снимок доставки: " : "Состояние получено: "}</dt><dd className="inline">{date(delivery.observed_at)}</dd></div>
      {delivery.last_transition_at && <div><dt className="inline">Последний переход: </dt><dd className="inline">{date(delivery.last_transition_at)}</dd></div>}
    </dl>
    <p className="text-xs">{STATUS_LABELS[delivery.state]}{delivery.reason && ` · ${resultReason(delivery.reason)}`}</p>
    <ol className="space-y-2">
      {delivery.steps.map(step => <li key={step.sequence} className="min-w-0 rounded-lg bg-surface-subtle p-2 text-xs">
        <p className="break-words font-medium">{step.step_id} · {deliveryExecution[step.execution]}</p>
        {step.command_id && <p className="break-all">Команда: {step.command_id}</p>}
        {step.last_transition_at && <p>Переход: {date(step.last_transition_at)}</p>}
        {step.gateway_elapsed_ms != null && <p>Доставка и выполнение: {step.gateway_elapsed_ms} мс</p>}
        {step.collection_elapsed_ms != null && <p>Сбор на агенте: {step.collection_elapsed_ms} мс</p>}
        {step.reason && <p>{resultReason(step.reason)}</p>}
        {step.evidence_state === "expired" && <p>Срок хранения результата в Endpoint истёк</p>}
        {step.observation && <p>{observedDeliveryOutcome(step)} · {deliverySource[step.observation.source]} · {completeness(step.observation.completeness) ?? "Полнота неизвестна"} · {date(step.observation.collected_at)}{step.observation.reason && ` · ${resultReason(step.observation.reason)}`}</p>}
      </li>)}
    </ol>
  </section>;
}

export function EndpointToolResult({run,onAttach,attaching=false,attachedSteps=[]}:{run:ToolRun;onAttach?:(runId:string,step:number)=>void;attaching?:boolean;attachedSteps?:readonly number[]}) {
  const result=run.safe_result;
  const delivery = run.delivery_snapshot;
  const moduleResult = result && "schema_version" in result && result.schema_version === "endpoint_module_operation_v1" ? result : null;
  const historicalDelivery = delivery != null && (
    delivery.state !== run.status ||
    (moduleResult != null && (delivery.state !== moduleResult.status ||
      delivery.steps.some(step => moduleResult.steps[step.sequence]?.status !== step.state)))
  );
  return <section aria-label="Выбранный результат" className="min-w-0 space-y-3"><div><h3 className="font-semibold text-slate-950">Результат проверки</h3><p className="mt-1 text-sm">{STATUS_LABELS[run.status]}</p><p className="break-words text-xs text-slate-500">Endpoint · {run.module_key??run.profile??"Диагностика"}{run.version?` · ${run.version}`:""}</p><p className="text-xs text-slate-500">Запуск: {date(run.created_at)}</p>{Object.keys(run.inputs).length>0&&<p className="break-words text-xs text-slate-500">Параметры запуска: {Object.entries(run.inputs).map(([k,v])=>`${k}: ${v}`).join(" · ")}</p>}</div>
    {run.error_code&&<p role="status" className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{reasonText(run.error_code)}</p>}
    {delivery && <ModuleDelivery delivery={delivery} runId={run.run_id} historical={historicalDelivery}/>}
    {!result?<p className="text-sm text-slate-500">{activeStatus(run.status)?"Ожидаем результат Endpoint. Проверка ещё не завершена.":run.status==="expired"?"Результат не получен до окончания срока ожидания.":"Сохранённый результат отсутствует. Запустите новую проверку."}</p>:
      "schema_version" in result&&result.schema_version==="endpoint_module_operation_v1"?<div className="space-y-4">{result.steps.map(step=><section key={step.sequence} className="space-y-3 rounded-xl border border-border p-3"><h4 className="text-sm font-semibold">{step.capability} · {STATUS_LABELS[step.status]}</h4>{step.safe_result?<><p className="text-xs text-slate-500">Собрано: {date(step.safe_result.collected_at)}</p>{step.safe_result.status==="failed"&&<p className="text-sm text-rose-700">Проверка завершена с ошибкой</p>}<ResultFacts rows={primitiveFacts(step.safe_result)}/></>:<p className="text-sm text-slate-500">Результат шага пока недоступен</p>}{onAttach&&<button type="button" className="button-base w-full border border-border p-2 text-sm" disabled={attaching||!step.safe_result||!["succeeded","failed"].includes(step.status)||attachedSteps.includes(step.sequence)} onClick={()=>onAttach(run.run_id,step.sequence)}>{attachedSteps.includes(step.sequence)?"В паспорте":"Приложить к паспорту"}</button>}</section>)}</div>:
      "profile" in result?<><p className="text-xs text-slate-500">Собрано: {date(result.collected_at)}</p>{result.profile==="diagnostic_v1"?<ResultFacts rows={[["Причина",result.reason],["Процессы",result.processes.length?result.processes.map(p=>`${p.name} · ${state(p.state)}`).join("\n"):"Список пуст"],["Предупреждения",result.warnings.length?result.warnings.join(" · "):"Нет"],["Журнал",result.log_excerpt??"Нет данных"]]}/>:<ResultFacts rows={contextFacts(result)}/>} {onAttach&&<button type="button" className="button-base w-full border border-border p-2 text-sm" disabled={attaching||activeStatus(run.status)||attachedSteps.includes(0)} onClick={()=>onAttach(run.run_id,0)}>{attachedSteps.includes(0)?"В паспорте":"Приложить к паспорту"}</button>}</>:<p role="alert">Формат результата не поддерживается</p>}
    {!result&&onAttach&&<button type="button" className="button-base w-full border border-border p-2 text-sm" disabled>{attachedSteps.includes(0)?"В паспорте":"Приложить к паспорту"}</button>}
  </section>;
}
