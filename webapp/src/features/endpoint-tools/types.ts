import type { EndpointContextSnapshot } from "../admin/endpoint-context-types";
import type { EndpointDiagnosticDeliveryV1, ModuleOperationDetailV1, ProcessFindResultV1 } from "./endpoint-module-types.generated";
export type InputControl = { readonly name:string; readonly value_type:"string"|"integer"; readonly minimum:number|null; readonly maximum:number|null; readonly enum_values:readonly string[]|null; readonly semantic_types?:readonly string[] };
export type FixedSetting = { readonly step_id:string; readonly parameter:string; readonly value:string|number };
export type ToolItem = { readonly module_key:string; readonly version:string; readonly title:string; readonly availability:"available"|"unavailable"|"unknown"; readonly reason_code:string|null; readonly input_controls:readonly InputControl[]; readonly fixed_settings:readonly FixedSetting[]; readonly capabilities:readonly string[] };
export type ToolCatalog = { readonly schema_version:"endpoint_tool_catalog_v1"; readonly ticket_id:string; readonly device_ref:string; readonly enabled:boolean; readonly can_run:boolean; readonly observed_at:string; readonly items:readonly ToolItem[]; readonly next_cursor:string|null; readonly profiles:readonly string[] };
export type ToolStatus = "create_pending"|"queued"|"delivered"|"acknowledged"|"running"|"succeeded"|"failed"|"canceled"|"expired";
export type DiagnosticResult = {readonly profile:"diagnostic_v1";readonly collected_at:string;readonly reason:"Диагностика по обращению";readonly warnings:readonly string[];readonly processes:readonly {name:string;state:string}[];readonly log_excerpt:string|null};
export type ToolRun = { readonly schema_version:"endpoint_tool_run_v1"; readonly run_id:string; readonly ticket_id:string; readonly device_ref:string; readonly kind:"module"|"context_collection"|"diagnostic"; readonly module_key:string|null; readonly version:string|null; readonly profile:string|null; readonly inputs:Readonly<Record<string,string|number>>; readonly status:ToolStatus; readonly remote_ref:string|null; readonly safe_result:ModuleOperationDetailV1|EndpointContextSnapshot|DiagnosticResult|null; readonly error_code:string|null; readonly delivery_snapshot?:EndpointDiagnosticDeliveryV1|null; readonly created_at:string; readonly batch_id:string|null; readonly attached_steps?:readonly number[] };
export type ToolBatch = {readonly schema_version:"endpoint_tool_batch_v1";readonly batch_id:string;readonly ticket_id:string;readonly status:"running"|"succeeded"|"partial"|"failed";readonly runs:readonly ToolRun[]};
export type ModuleBatch = Omit<ToolBatch, "schema_version"> & {readonly schema_version: "endpoint_tool_module_batch_v1"};
export type ModuleRecipeSelection = {
  readonly module_key: string;
  readonly version: string;
  readonly inputs: Readonly<Record<string, string | number>>;
};
export type RunSelection = {readonly run_id:string;readonly module_key:string|null;readonly version:string|null;readonly profile:string|null};
export const STATUS_LABELS:Record<ToolStatus,string> = {create_pending:"Ожидает отправки",queued:"В очереди Endpoint",delivered:"Доставлено агенту",acknowledged:"Принято агентом",running:"Выполняется",succeeded:"Завершено",failed:"Ошибка проверки",canceled:"Отменено",expired:"Время ожидания истекло"};
export function activeStatus(status:ToolStatus|undefined) { return status!=null && !["succeeded","failed","canceled","expired"].includes(status); }
export function processSearchIncomplete(result: ProcessFindResultV1) {
  return result.status === "failed" || result.error_code === "process_find_name_unavailable";
}
export const PROFILE_LABELS:Record<string,string> = {baseline_v1:"Основной контекст",health_v1:"Состояние системы",network_v1:"Сеть",inventory_v1:"Оборудование",session_v1:"Текущий сеанс",diagnostic_v1:"Диагностика"};
export const REASON_LABELS:Record<string,string> = {device_offline:"Агент не в сети",agent_facts_missing:"Недостаточно данных об агенте",platform_unsupported:"Платформа не поддерживается",agent_version_unsupported:"Версия агента не поддерживается",capability_not_announced:"Агент не объявил этот инструмент",feature_disabled:"Отключено в Endpoint",network_policy_missing:"Нет разрешённой сетевой политики",invalid_recipe:"Некорректный модуль",endpoint_schema_not_supported:"Формат инструмента не поддерживается",endpoint_forbidden:"У Helpdesk нет доступа к Endpoint",endpoint_unauthorized:"Подключение к Endpoint требует проверки",endpoint_result_expired:"Результат на Endpoint больше недоступен",endpoint_device_changed:"Устройство обращения изменилось",endpoint_idempotency_conflict:"Параметры запроса изменились",endpoint_tools_disabled:"Рабочее пространство пока выключено"};
export function reasonText(code:string|null|undefined) { return code ? REASON_LABELS[code] ?? "Endpoint не смог выполнить проверку" : "Доступность неизвестна"; }
