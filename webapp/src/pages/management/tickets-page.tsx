import { useQuery } from "@tanstack/react-query";
import { useDeferredValue, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { Badge } from "../../components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { PageHeading } from "../../components/ui/page-heading";
import { Select } from "../../components/ui/select";
import { fetchManagementTickets, fetchTicketProgress, type TicketProgress } from "../../features/management/api";
import { getTicketStatusTone } from "../../features/tickets/status-presentation";

const dateFormat = new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" });
const eventLabels: Record<string, string> = {
  status_changed: "Изменён статус",
  assignee_changed: "Изменён исполнитель",
  queue_changed: "Изменена очередь",
  priority_changed: "Изменён приоритет",
};

function ProgressCard({ progress }: { progress: TicketProgress }) {
  const { ticket, timeline } = progress;
  return (
    <section aria-labelledby="management-progress-title">
      <Card>
        <CardHeader>
          <CardTitle id="management-progress-title">Ход выполнения {ticket.code}</CardTitle>
          <p className="text-sm text-slate-600">{ticket.title}</p>
        </CardHeader>
        <CardContent className="space-y-5">
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div><dt className="text-slate-500">Статус</dt><dd>{ticket.status_label}</dd></div>
            <div><dt className="text-slate-500">Исполнитель</dt><dd>{ticket.assignee || "Не назначен"}</dd></div>
            <div><dt className="text-slate-500">Очередь</dt><dd>{ticket.queue || "Без очереди"}</dd></div>
            <div><dt className="text-slate-500">Приоритет</dt><dd>{ticket.priority}</dd></div>
            <div><dt className="text-slate-500">Создана</dt><dd>{dateFormat.format(new Date(ticket.created_at))}</dd></div>
            <div><dt className="text-slate-500">Срок решения</dt><dd>{ticket.resolution_due_at ? dateFormat.format(new Date(ticket.resolution_due_at)) : "Срок не задан"}</dd></div>
          </dl>
          {ticket.sla_breached ? <Badge tone="danger">Нарушен SLA</Badge> : null}
          <div className="space-y-2 border-t border-border pt-3">
            <h3 className="font-semibold">Изменения</h3>
            {timeline.length ? (
              <ol className="divide-y divide-border text-sm">
                {timeline.map(event => (
                  <li className="grid gap-1 py-2" key={event.id}>
                    <span>{eventLabels[event.type] ?? "Заявка обновлена"}</span>
                    {event.to_status_label ? <span>{[event.from_status_label, event.to_status_label].filter(Boolean).join(" → ")}</span> : null}
                    <time className="text-slate-500" dateTime={event.at}>{dateFormat.format(new Date(event.at))}</time>
                  </li>
                ))}
              </ol>
            ) : <p className="text-sm text-slate-500">Изменений пока нет.</p>}
          </div>
        </CardContent>
      </Card>
    </section>
  );
}

export function ManagementTicketsPage() {
  const [params] = useSearchParams();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const deferredSearch = useDeferredValue(search.trim());
  const selected = params.get("ticket");
  const queue = useQuery({
    queryKey: ["management-tickets", deferredSearch, status],
    queryFn: () => fetchManagementTickets(deferredSearch, status),
    refetchInterval: 30_000,
  });
  const progress = useQuery({
    queryKey: ["management-ticket-progress", selected],
    queryFn: () => fetchTicketProgress(selected!),
    enabled: Boolean(selected),
    refetchInterval: 30_000,
  });

  return (
    <section className="space-y-4">
      <PageHeading eyebrow="Руководитель" title="Контроль заявок"
        description="Статусы, исполнители и сроки по последним 100 заявкам." />
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <Card className={selected ? "hidden xl:block" : undefined}>
          <CardHeader className="grid gap-3 sm:grid-cols-[1fr_auto]">
            <Input aria-label="Поиск по заявкам" maxLength={120} value={search} placeholder="Номер или название" onChange={event => setSearch(event.target.value)} />
            <Select aria-label="Статус заявки" value={status} onChange={event => setStatus(event.target.value)}>
              <option value="">Все статусы</option>
              {queue.data?.statuses.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
            </Select>
          </CardHeader>
          <CardContent>
            {queue.isError ? <p role="alert" className="text-rose-700">Не удалось загрузить заявки.</p>
              : queue.isPending ? <p className="text-slate-500">Загружаем заявки…</p>
              : queue.data.tickets.length ? (
                <ul className="divide-y divide-border">
                  {queue.data.tickets.map(ticket => (
                    <li key={ticket.id}>
                      <Link
                        aria-current={selected === ticket.id ? "true" : undefined}
                        aria-label={`${ticket.code} ${ticket.title}`}
                        className={`grid gap-2 rounded-panel px-2 py-3 hover:bg-slate-50 sm:grid-cols-[minmax(0,1fr)_auto] ${selected === ticket.id ? "bg-brand-50" : ""}`}
                        to={`?ticket=${encodeURIComponent(ticket.id)}`}
                      >
                        <span className="min-w-0">
                          <span className="block text-xs font-semibold text-slate-500">{ticket.code}</span>
                          <span className="block break-words font-medium text-slate-900">{ticket.title}</span>
                          <span className="block break-words text-sm text-slate-500">{ticket.assignee || "Не назначен"}</span>
                        </span>
                        <span className="flex flex-wrap items-start gap-2">
                          <Badge tone={getTicketStatusTone(ticket.status)}>{ticket.status_label}</Badge>
                          {ticket.sla_breached ? <Badge tone="danger">SLA</Badge> : null}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : <p className="text-slate-500">Заявок по этим условиям нет.</p>}
          </CardContent>
        </Card>
        {selected ? (
          <div className="space-y-3">
            <Link to="?" className="inline-block text-sm font-semibold text-brand-800 underline xl:hidden">К списку заявок</Link>
            {progress.isError ? <p role="alert" className="text-rose-700">{progress.error.message}</p>
              : progress.isPending ? <p className="text-slate-500">Загружаем ход выполнения…</p>
              : <ProgressCard progress={progress.data} />}
          </div>
        ) : <p className="hidden px-2 py-3 text-sm text-slate-500 xl:block">Выберите заявку, чтобы открыть историю изменений.</p>}
      </div>
    </section>
  );
}
