import type { ReactNode } from "react";
import { ArrowUpRight, Check, Clock3, Menu } from "lucide-react";
import type { SupportQueuePayload } from "../../../features/queues/api";
import { mapWorkspaceTicketItems } from "../../../features/queues/support-workspace-mappers";
import "./simple-support.css";

export type SimpleQueueFilter = "open" | "new" | "mine" | "waiting" | "completed" | "sla_risk";
export type MailQueueFilter = "" | "email" | "triage";

export type SimpleSupportQueueProps = {
  mailFilter?: MailQueueFilter; onMailFilterChange?: (filter: MailQueueFilter) => void;
  queue?: SupportQueuePayload; actorId?: string; canWork: boolean; filter: SimpleQueueFilter;
  search: string; loading?: boolean; error?: boolean; pending?: boolean; compact?: boolean;
  collapsed?: boolean; onToggleCollapsed?: () => void; selectedTicketId?: string | null; activeQueueId?: string | null;
  onFilterChange: (filter: SimpleQueueFilter) => void; onSearchChange: (value: string) => void;
  onOpenTicket: (id: string) => void; onTakeTicket: (id: string) => void; onAdvanced?: () => void;
  onOpenQueue?: () => void;
  onReturnToTicket?: () => void; returnTicketLabel?: string;
  view?: "tickets" | "actions"; onViewChange?: (view: "tickets" | "actions") => void; actionCenter?: ReactNode;
  onQueueChange?: (id: string | null) => void;
};
const FILTERS: Array<[SimpleQueueFilter, string]> = [["open", "Открытые"], ["new", "Новые"], ["mine", "Мои"], ["waiting", "Ожидают ответа"], ["completed", "Завершённые"]];

export function MailQueueFilterSelect({ value, onChange }: { value: MailQueueFilter; onChange: (value: MailQueueFilter) => void }) {
  return <select className="max-w-full rounded-lg border border-border bg-white px-2 py-1 text-slate-950" aria-label="Источник обращения" value={value}
    onChange={event => onChange(event.target.value as MailQueueFilter)}>
    <option value="">Все источники</option>
    <option value="email">Почта</option>
    <option value="triage">Почта · требует разбора</option>
  </select>;
}

function MailQueueBadges({ item }: { item: SupportQueuePayload["tickets"][number] }) {
  return item.source === "email" ? <span className="simple-inline mt-1">
    <span className="simple-badge">Почта</span>
    {item.requires_triage ? <span className="simple-badge" data-tone="warning">Требует разбора</span> : null}
  </span> : null;
}

export function SimpleSupportQueue(props: SimpleSupportQueueProps) {
  const { queue, compact, selectedTicketId, onOpenTicket } = props;
  const actionsView = !compact && props.view === "actions";
  const tickets = mapWorkspaceTicketItems(queue, selectedTicketId ?? null);
  const compactControls = <div className="simple-queue__compact-controls">
    {props.onToggleCollapsed ? <button className="simple-button" aria-label={props.collapsed ? "Показать список заявок" : "Скрыть список заявок"} aria-expanded={!props.collapsed} title={props.collapsed ? "Раскрыть очередь рядом с тикетом" : "Свернуть очередь до миниатюр"} onClick={props.onToggleCollapsed} type="button"><Menu size={17} aria-hidden /></button> : null}
    {props.onOpenQueue ? <button className="simple-button simple-queue__full" aria-label="Открыть всю очередь" title="Открыть всю очередь" onClick={props.onOpenQueue} type="button"><ArrowUpRight size={17} aria-hidden />{!props.collapsed ? <span>Вся очередь</span> : null}</button> : null}
  </div>;
  if (compact && props.collapsed) return <section className="simple-queue simple-queue--compact simple-queue--collapsed" aria-label="Список заявок">
    <header className="simple-queue__mini-header">{compactControls}<div className="simple-queue__mini-caption"><span>Обращения</span><span className="simple-queue__mini-count" aria-label={`Обращений в списке: ${tickets.length}`}>{tickets.length}</span></div></header>
    <div className="simple-queue__miniatures">{tickets.map((ticket, index) => <button type="button" key={ticket.id} className="simple-queue__miniature" aria-current={ticket.active ? "true" : undefined} aria-label={`${ticket.code} · ${ticket.statusLabel} · SLA: ${ticket.nextDueLabel}${ticket.unread ? " · Есть непрочитанные сообщения" : ""}`} title={`${ticket.subject}\n${ticket.statusLabel}\nSLA: ${ticket.nextDueLabel}`} onClick={()=>onOpenTicket(ticket.id)}>
      <strong><span>{ticket.code}</span>{ticket.unread ? <span className="simple-queue__mini-unread" aria-label="Есть непрочитанные сообщения" title="Есть непрочитанные сообщения" /> : ticket.active ? <Check size={12} aria-hidden /> : null}</strong>
      <span className="simple-queue__mini-subject">{ticket.subject}</span>
      <MailQueueBadges item={queue!.tickets[index]} />
      <span className="simple-badge" data-tone={ticket.statusTone}>{ticket.statusLabel}</span>
      <span className="simple-queue__mini-sla" data-risk={ticket.slaRisk} data-overdue={ticket.nextDueLabel.startsWith("Просрочено")} data-empty={ticket.nextDueLabel === "Нет срока"}><Clock3 size={11} aria-hidden />{ticket.slaRisk ? ticket.nextDueLabel.startsWith("Просрочено") ? "SLA нарушен" : "SLA скоро срок" : ticket.nextDueLabel === "Нет срока" ? "SLA: нет данных" : ticket.nextDueLabel.startsWith("На паузе") ? "SLA на паузе" : "SLA в норме"}</span>
    </button>)}</div>
  </section>;
  return <section className={`simple-queue${compact ? " simple-queue--compact" : ""}`} aria-label={compact ? "Моя рабочая очередь" : "Очередь обращений"}>
    {compact ? compactControls : null}
    {!compact ? <div className="simple-queue__heading simple-queue__heading--unified"><div><p className="simple-eyebrow">Рабочее место / заявки</p><button className="simple-link simple-queue__return" type="button" disabled={!props.onReturnToTicket} title={props.onReturnToTicket ? "Вернуться к открытому обращению без потери ответа" : "Сначала откройте обращение из списка"} onClick={props.onReturnToTicket}>← Вернуться к обращению{props.returnTicketLabel ? ` ${props.returnTicketLabel}` : ""}</button><h2>Очередь обращений</h2>
      {!compact && props.onViewChange ? <div className="simple-tabs simple-queue__views" role="tablist" aria-label="Вид очереди">{([["tickets", "Обращения"], ["actions", "Действия"]] as const).map(([id, label]) => <button key={id} type="button" role="tab" aria-selected={(props.view ?? "tickets") === id} onClick={() => props.onViewChange?.(id)}>{label}</button>)}</div> : null}</div>
      {!compact ? <input className="simple-queue__shared-search" aria-label="Поиск обращений" placeholder="Номер, тема, сотрудник, услуга или устройство" type="search" value={props.search} onChange={event => props.onSearchChange(event.target.value)} /> : null}
      {props.onAdvanced && <details className="simple-queue__more"><summary>Ещё</summary><button className="simple-button" onClick={props.onAdvanced} type="button">Расширенные инструменты очереди</button></details>}</div> : null}
    {queue?.queue_mode === "unified" ? <p className="simple-queue__mode">Единая очередь · все операторы поддержки</p> : null}
    <div className="simple-queue__toolbar" hidden={actionsView && (queue?.queue_mode === "unified" || !props.onQueueChange || !(queue?.summary.queue_counts?.length))}>
      {!actionsView ? <div className="simple-tabs simple-queue__filters" role="tablist" aria-label="Фильтры обращений">{FILTERS.map(([id, label]) => <button type="button" role="tab" data-filter={id} aria-selected={props.filter === id} key={id} onClick={() => props.onFilterChange(id)}>{label}</button>)}</div> : null}
      {!actionsView && props.onMailFilterChange
        ? <MailQueueFilterSelect value={props.mailFilter ?? ""} onChange={props.onMailFilterChange} /> : null}
      {compact ? <input aria-label="Поиск обращений" placeholder="Поиск по номеру, теме, сотруднику" type="search" value={props.search} onChange={(event) => props.onSearchChange(event.target.value)} /> : null}
      {queue?.queue_mode !== "unified" && props.onQueueChange && (queue?.summary.queue_counts?.length ?? 0) > 0 ? <select aria-label="Очередь" value={props.activeQueueId ?? ""} onChange={(event) => props.onQueueChange?.(event.target.value || null)}>
        <option value="">Все очереди</option>{queue?.summary.queue_counts?.map((item) => <option key={item.id ?? item.code} value={item.code ?? String(item.id)}>{item.name ?? item.code}</option>)}</select> : null}
    </div>
    {actionsView ? props.actionCenter : <>
    {props.error ? <p role="alert" className="simple-notice">{queue ? "Не удалось обновить очередь. Показаны ранее загруженные обращения." : "Не удалось загрузить очередь. Обновите список."}</p> : null}
    {props.loading && !queue ? <p role="status" className="simple-empty">Загружаем обращения…</p> : null}
    {!props.loading && !props.error && tickets.length === 0 ? <p className="simple-empty">В этой очереди пока нет обращений. Измените фильтр или поиск.</p> : null}
    {compact ? <><p className="simple-queue__count">Рабочий список · {tickets.length}</p><div className="simple-queue__cards">{tickets.map((ticket, index) => <button className="simple-queue__card" aria-current={ticket.active ? "true" : undefined} type="button" key={ticket.id} onClick={() => onOpenTicket(ticket.id)}>
      <span className="simple-queue__card-top"><b>{ticket.code}</b><span className="simple-badge" data-tone={ticket.statusTone}>{ticket.statusLabel}</span></span>
      <strong>{ticket.subject}</strong><MailQueueBadges item={queue!.tickets[index]} /><span className="simple-muted">{ticket.requester}</span>{ticket.hiddenFromWorkspace ? <span className="simple-badge">Скрыт</span> : null}{ticket.archivedAt ? <span className="simple-badge">Архив</span> : null}
      <span className="simple-queue__card-top"><span className="simple-badge" data-tone={ticket.priorityTone}>{ticket.priority}</span><span className={ticket.slaRisk ? "simple-risk" : "simple-muted"}>{ticket.nextDueLabel}</span>{ticket.unread ? <span aria-label="Есть непрочитанные сообщения" className="simple-unread" /> : null}</span>
    </button>)}</div></> : tickets.length ? <div className="simple-queue__table-wrap"><table><thead><tr>{["Номер", "Тема", "Сотрудник", "Приоритет", "Статус", "Исполнитель", "SLA", "Сообщения"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
      <tbody>{tickets.map((ticket, index) => {
        const raw = queue!.tickets[index];
        return <tr key={ticket.id} className="simple-queue__row" aria-selected={ticket.active} tabIndex={0} title="Открыть карточку обращения"
          onClick={event=>{if(event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || (event.target instanceof Element && event.target.closest('button,a,input,select,textarea,[contenteditable="true"]')) || window.getSelection()?.toString())return;onOpenTicket(ticket.id);}}
          onKeyDown={event=>{if(event.target===event.currentTarget && !event.defaultPrevented && (event.key==="Enter" || event.key===" ")){event.preventDefault();onOpenTicket(ticket.id);}}}><td><button className="simple-link" type="button" onClick={() => onOpenTicket(ticket.id)}>{ticket.code}</button></td>
          <td><strong>{ticket.subject}</strong><MailQueueBadges item={raw} /></td><td>{ticket.requester}</td><td><span className="simple-badge" data-tone={ticket.priorityTone}>{ticket.priority}</span></td>
          <td><span className="simple-badge" data-tone={ticket.statusTone}>{ticket.statusLabel}</span></td><td>{ticket.assigneeLabel}</td>
          <td><span className={ticket.slaRisk ? "simple-risk" : ""}>{ticket.nextDueLabel}</span></td><td>{raw.unread_user_messages ? <span aria-label={`${raw.unread_user_messages} непрочитанных`} className="simple-badge" data-tone="brand">{raw.unread_user_messages}</span> : "—"}</td>
          </tr>;
      })}</tbody></table></div> : null}
    {!compact ? <p className="simple-queue__footer simple-muted">Обращений в списке: {queue?.summary.visible_count ?? tickets.length}. Обновление каждые 15 секунд.</p> : null}
    </>}
  </section>;
}
