import { createContext, useContext } from "react";
import { useQueries } from "@tanstack/react-query";
import { getRun, toolReadAccessLost } from "./api";
import { processSearchIncomplete, type ModuleBatch } from "./types";
import { runQueryKey } from "./use-endpoint-tools";

const EVENT_RECIPE = "diagnostics.application.events";
const PROCESS_RECIPE = "process.presence.check";
export const TicketRegistrationTimeContext = createContext<string | null>(null);

function elapsed(seconds: number) {
  const minutes = Math.floor(seconds / 60);
  const remainder = seconds % 60;
  return [minutes && `${minutes} мин`, (remainder || !minutes) && `${remainder} с`].filter(Boolean).join(" ");
}

function offset(eventTime: number, reference: string, label: string) {
  const difference = eventTime - Date.parse(reference);
  const seconds = Math.floor(Math.abs(difference) / 1000);
  const duration = seconds ? elapsed(seconds) : "менее 1 с";
  if (difference < 0) return `За ${duration} до ${label}`;
  if (difference > 0) return `Через ${duration} после ${label}`;
  return `Время совпадает со временем ${label}`;
}

function displayTime(value: string) {
  return new Date(value).toLocaleString("ru-RU");
}

export function ApplicationTiming({ group, account, device }: {
  group: ModuleBatch;
  account: string;
  device: string;
}) {
  const ticketCreatedAt = useContext(TicketRegistrationTimeContext);
  const relevantRuns = group.runs.filter(run =>
    (run.status === "succeeded" || run.status === "failed") &&
    (run.module_key === EVENT_RECIPE || run.module_key === PROCESS_RECIPE));
  const canCompare = ticketCreatedAt && Number.isFinite(Date.parse(ticketCreatedAt)) &&
    relevantRuns.some(run => run.module_key === EVENT_RECIPE) &&
    relevantRuns.some(run => run.module_key === PROCESS_RECIPE);
  const results = useQueries({ queries: canCompare ? relevantRuns.map(run => ({
    queryKey: runQueryKey(account, group.ticket_id, device, run),
    queryFn: ({ signal }) => getRun(group.ticket_id, run.run_id, signal),
    retry: false,
  })) : [] });
  if (!ticketCreatedAt || results.some(result => toolReadAccessLost(result.error))) return null;

  const steps = results.flatMap(({ data }) => {
    const operation = data?.safe_result;
    if (data?.device_ref !== device || data.batch_id !== group.batch_id ||
        !operation || !("schema_version" in operation) || operation.schema_version !== "endpoint_module_operation_v1") return [];
    return operation.steps.flatMap(step => step.safe_result ? [{
      key: `${data.run_id}:${step.sequence}`, moduleKey: data.module_key, processName: data.inputs.name, fact: step.safe_result,
    }] : []);
  });
  const processes = steps.flatMap(({ key, moduleKey, processName, fact }) => {
    if (moduleKey !== PROCESS_RECIPE || fact.schema_version !== "process_find_result_v1" ||
        !Number.isFinite(Date.parse(fact.collected_at))) return [];
    const presence = fact.present ? "Найден" : "Не найден";
    const finding = processSearchIncomplete(fact) ? "Не удалось установить" : presence;
    return [{ key, name: typeof processName === "string" ? processName : "Поиск процесса", finding, time: fact.collected_at }];
  });
  const events = steps.flatMap(({ key, moduleKey, fact }) => {
    if (moduleKey !== EVENT_RECIPE || fact.status !== "succeeded") return [];
    if (fact.schema_version !== "eventlog_metadata_result_v1" && fact.schema_version !== "eventlog_query_result_v1" &&
        fact.schema_version !== "eventlog_recent_errors_result_v1") return [];
    if (fact.schema_version === "eventlog_metadata_result_v1" && fact.profile !== "application") return [];
    return (fact.events ?? []).flatMap((event, index) => Number.isFinite(Date.parse(event.timestamp))
      ? [{ ...event, key: `${key}:${index}` }] : []);
  });
  if (!processes.length || !events.length) return null;

  return <section aria-label="Сопоставление по времени" className="space-y-3 rounded-lg border border-border p-3 text-sm">
    <h4 className="font-semibold">Сопоставление по времени</h4>
    <p>Заявка зарегистрирована <time dateTime={ticketCreatedAt}>{displayTime(ticketCreatedAt)}</time></p>
    <ul className="space-y-1">
      {processes.map(process => <li key={process.key}>
        {process.name} · {process.finding} · <time dateTime={process.time}>{displayTime(process.time)}</time>
      </li>)}
    </ul>
    <ul className="space-y-2">
      {events.map(event => <li key={event.key} className="rounded-md bg-surface-subtle p-2">
        <p>{event.provider} · {event.event_id} · <time dateTime={event.timestamp}>{displayTime(event.timestamp)}</time></p>
        <p>{offset(Date.parse(event.timestamp), ticketCreatedAt, "регистрации заявки")}</p>
        {processes.map(process => <p key={process.key}>
          {offset(Date.parse(event.timestamp), process.time, "поиска процесса")} · {process.name}
        </p>)}
      </li>)}
    </ul>
    <p className="text-xs text-slate-500">Причина сбоя требует отдельной проверки.</p>
  </section>;
}
