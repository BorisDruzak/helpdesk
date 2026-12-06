import type { ReactNode } from "react";
import { contextDate } from "../admin/endpoint-context-view";
import type { EndpointDiagnosticSessionV1 } from "./endpoint-module-types.generated";

export function TicketContextPanel({ requester, device, agent, children }: {
  requester: ReactNode;
  device: ReactNode;
  agent: ReactNode;
  children?: ReactNode;
}) {
  return <div className="space-y-3">
    <div data-context-layer="requester">{requester}</div>
    <div data-context-layer="device">{device}</div>
    <div data-context-layer="agent">{agent}</div>
    {children}
  </div>;
}

const presenceLabels = {
  current: "Подключён",
  no_current_session: "Нет текущего подключения",
  stale: "Присутствие устарело",
  unknown: "Неизвестно",
};
const interactiveLabels = { present: "Сеанс открыт", absent: "Сеанс отсутствует", unknown: "Неизвестно" };
const browserNames = { chrome: "Google Chrome", yandex: "Яндекс Браузер" };
const browserLabels = { active: "Активен", closed: "Закрыт", not_installed: "Не установлен", unknown: "Неизвестно" };
const observationReasons = { stale: "Данные устарели", unavailable: "Наблюдение недоступно", unobserved: "Нет наблюдения" };

function FactTime({ value }: { value?: string | null }) {
  return value ? <time dateTime={value}>{contextDate(value)}</time> : "Нет данных";
}

export function EndpointAgentContext({ diagnostic, contextLastSeen, historicalVersion }: {
  diagnostic?: EndpointDiagnosticSessionV1 | null;
  contextLastSeen?: string | null;
  historicalVersion?: { version: string; observedAt: string } | null;
}) {
  const presence = diagnostic?.service_presence;
  const interactive = diagnostic?.interactive;
  const current = presence?.state === "current";
  const capabilities = current ? presence.effective_capabilities : [];
  const lastSeen = presence?.last_seen_at ?? contextLastSeen;
  const useHistoricalVersion = !presence?.agent_version && historicalVersion;

  return (
    <section className="mt-3 space-y-2 text-sm" aria-label="Диагностика агента Endpoint">
      <dl className="grid gap-2">
        <div>
          <dt className="text-xs text-slate-500">Служебное подключение агента</dt>
          <dd>
            {presenceLabels[presence?.state ?? "unknown"]}
            {presence ? <> · Gateway · <FactTime value={presence.observed_at} /></> : null}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-slate-500">Последняя связь</dt>
          <dd><FactTime value={lastSeen} />{lastSeen ? presence?.last_seen_at ? " · Gateway" : " · Контекст Endpoint" : null}</dd>
        </div>
        <div>
          <dt className="text-xs text-slate-500">
            {(!current && presence?.agent_version) || useHistoricalVersion ? "Последняя известная версия агента" : "Версия агента"}
          </dt>
          <dd>{useHistoricalVersion ? <>{historicalVersion.version} · Снимок заявки · <FactTime value={historicalVersion.observedAt} /></>
            : presence?.agent_version ?? "Нет данных"}</dd>
        </div>
        {current ? <div>
          <dt className="text-xs text-slate-500">Возможности текущего подключения</dt>
          <dd>{capabilities.length ? <details>
            <summary className="cursor-pointer">Доступно {capabilities.length}</summary>
            <ul className="mt-1 break-all">{capabilities.map((name) => <li key={name}>{name}</li>)}</ul>
          </details> : "Нет доступных возможностей"}</dd>
        </div> : null}
        <div>
          <dt className="text-xs text-slate-500">Пользовательская сессия</dt>
          <dd>
            {interactiveLabels[interactive?.state ?? "unknown"]}
            {interactive ? <> · session_v1{interactive.observed_at ? <> · <FactTime value={interactive.observed_at} /></> : null}
              {interactive.reason ? " · " + observationReasons[interactive.reason] : null}</> : null}
          </dd>
        </div>
        {diagnostic?.browsers.map((browser) => (
          <div key={browser.browser_family}>
            <dt className="text-xs text-slate-500">{browserNames[browser.browser_family]}</dt>
            <dd>
              <span>
                {browserLabels[browser.state]} · Browser Sensor
                {browser.observed_at ? <> · <FactTime value={browser.observed_at} /></> : null}
                {browser.reason ? " · " + observationReasons[browser.reason] : null}
              </span>
              {browser.extension_seen_at ? <span className="block text-xs text-slate-400">
                Последний сигнал расширения · <FactTime value={browser.extension_seen_at} />
              </span> : null}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
