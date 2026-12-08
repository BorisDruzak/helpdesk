import { useDeferredValue, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import {
  fetchMailContacts, fetchMailIntakeStatus, isMailAccessDenied, saveAdminMailContact,
  type MailContact, type MailContactList, type MailContactMapping, type MailIntakeStatus,
} from "./api";
import { describeMailContact, MailContactEditor, mailContactStateLabels } from "./contact-editor";
import { MailContactMembers } from "./contact-members";

const dateFormat = new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short" });
const pageSize = 25;

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : dateFormat.format(date);
}

function intakeLabel(status: MailIntakeStatus) {
  if (!status.enabled) return "Приём отключён";
  if (!status.configured) return "Требуется настройка ящика";
  if (status.last_error) return "Проверка ящика завершилась ошибкой";
  return status.last_success_at ? "Проверка ящика прошла" : "Ожидает первой проверки";
}

export function AdminMailIntake() {
  const status = useQuery({
    queryKey: ["mail-intake", "status"],
    queryFn: ({ signal }) => fetchMailIntakeStatus(signal),
    retry: false,
  });
  const data = status.data;
  const denied = isMailAccessDenied(status.error);

  return <section className="surface-panel min-w-0 space-y-4 p-4" aria-labelledby="mail-intake-heading">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="font-semibold" id="mail-intake-heading">Приём обращений по почте</h2>
      {!denied ? <Button type="button" size="sm" variant="outline" disabled={status.isFetching}
        onClick={() => void status.refetch()}>Обновить статус</Button> : null}
    </div>
    {status.isPending ? <p role="status">Загружаем состояние ящика…</p> : null}
    {status.isError ? <p role="alert" className="text-sm text-rose-700">{denied
      ? "Доступ к приёму обращений по почте ограничен." : "Не удалось загрузить состояние почтового ящика."}</p> : null}
    {data && !denied ? <>
      <div className="flex flex-wrap items-center gap-2" role="status">
        <Badge tone={data.last_error && data.enabled && data.configured ? "danger" : data.enabled && data.configured && data.last_success_at ? "success" : "neutral"}>
          {intakeLabel(data)}
        </Badge>
        {data.inbox_address ? <span className="break-all text-sm">{data.inbox_address}</span> : null}
      </div>
      {data.last_poll_at || data.last_success_at ? <dl className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-slate-700">
        {data.last_poll_at ? <div><dt>Последняя попытка</dt><dd>{formatDate(data.last_poll_at)}</dd></div> : null}
        {data.last_success_at ? <div><dt>Последняя успешная проверка</dt><dd>{formatDate(data.last_success_at)}</dd></div> : null}
      </dl> : null}
      {data.last_error === "inbound_configuration_invalid" ? <p role="alert" className="text-sm text-rose-700">Сервер отклонил параметры входящей почты.</p> : null}
      {!data.enabled || !data.configured
        ? <p className="text-sm text-slate-600">Включите приём и настройте IMAP-ящик и учётные данные в конфигурации сервера Helpdesk. После первой проверки обновите статус.</p> : null}
      <MailContactListPanel />
    </> : null}
  </section>;
}

type ActiveContact = { contact: MailContact; mode: "mapping" | "members" };

function MailContactListPanel() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [active, setActive] = useState<ActiveContact | null>(null);
  const deferredSearch = useDeferredValue(search.trim());
  const queryKey = ["mail-intake", "contacts", deferredSearch, page] as const;
  const list = useQuery({
    queryKey,
    queryFn: ({ signal }) => fetchMailContacts(deferredSearch, pageSize, page * pageSize, signal),
    retry: false,
  });
  const save = useMutation({
    mutationFn: ({ id, mapping }: { id: MailContact["id"]; mapping: MailContactMapping }) => saveAdminMailContact(id, mapping),
    onSuccess: ({ contact }) => {
      queryClient.setQueryData<MailContactList>(queryKey, current => current && ({
        ...current, contacts: current.contacts.map(item => item.id === contact.id ? contact : item),
      }));
      void queryClient.invalidateQueries({ queryKey: ["mail-intake", "contacts"] });
      void queryClient.invalidateQueries({ queryKey: ["ticket-mail-contact"] });
      void queryClient.invalidateQueries({ queryKey: ["tickets-workspace-queue"] });
      setActive(null);
    },
  });
  const rows = list.data?.contacts ?? [];
  const denied = isMailAccessDenied(list.error);

  function open(contact: MailContact, mode: ActiveContact["mode"]) {
    if (save.isPending) return;
    save.reset();
    setActive({ contact, mode });
  }

  return <div className="min-w-0 space-y-3 border-t border-border pt-4">
    <div className="flex flex-wrap items-center gap-3">
      <h3 className="font-semibold">Почтовые контакты</h3>
      {!denied ? <Input type="search" className="w-full max-w-sm" aria-label="Поиск почтовых контактов" placeholder="Адрес или имя отправителя"
        value={search} disabled={!!active} maxLength={254}
        onChange={event => { setSearch(event.target.value); setPage(0); }} /> : null}
    </div>
    {save.isSuccess ? <p role="status" className="text-sm text-emerald-700">Контакт сохранён.</p> : null}
    {active?.mode === "mapping" && !denied ? <MailContactEditor key={active.contact.id} contact={active.contact} canManageState
      saving={save.isPending} error={save.error} onCancel={() => setActive(null)}
      onSave={mapping => save.mutate({ id: active.contact.id, mapping })} /> : null}
    {active?.mode === "members" && !denied ? <MailContactMembers key={active.contact.id} contact={active.contact} onClose={() => setActive(null)} /> : null}
    {list.isPending ? <p role="status">Загружаем контакты…</p> : null}
    {list.isError ? <p role="alert" className="text-sm text-rose-700">
      {denied ? "Недостаточно прав для просмотра почтовых контактов." : "Не удалось загрузить почтовые контакты."}
      {!denied ? <button className="ml-1 underline" type="button" onClick={() => void list.refetch()}>Повторить</button> : null}
    </p> : null}
    {list.data && !denied ? <>
      {rows.length ? <ul className="divide-y divide-border" aria-label="Почтовые контакты">
        {rows.map(contact => <li key={contact.id} className="flex flex-wrap items-start justify-between gap-2 py-2 text-sm">
          <div className="min-w-0 space-y-1">
            <p className="break-all font-medium">{contact.email}</p>
            {describeMailContact(contact) ? <p className="break-words text-slate-600">{describeMailContact(contact)}</p> : null}
            <Badge tone={contact.state === "pending" ? "warning" : contact.state === "blocked" ? "danger" : "neutral"}>
              {mailContactStateLabels[contact.state]}
            </Badge>
          </div>
          <div className="flex flex-wrap gap-2">
            {contact.state === "mapped" && contact.target_kind === "organization" ? <Button type="button" size="sm" variant="outline"
              disabled={save.isPending || !!active} aria-label={`Доступ к истории ${contact.email}`} onClick={() => open(contact, "members")}>Доступ к истории</Button> : null}
            <Button type="button" size="sm" variant="outline" aria-label={`Настроить контакт ${contact.email}`}
              disabled={save.isPending || !!active} onClick={() => open(contact, "mapping")}>Настроить</Button>
          </div>
        </li>)}
      </ul> : <p className="text-sm text-slate-600">{deferredSearch ? "Совпадений не найдено." : "Почтовых контактов пока нет."}</p>}
      {page || list.data.total > pageSize ? <nav className="flex flex-wrap items-center gap-2" aria-label="Страницы почтовых контактов">
        <Button type="button" size="sm" variant="outline" disabled={page === 0 || list.isFetching || !!active} onClick={() => setPage(current => current - 1)}>Назад</Button>
        <span className="text-sm">Страница {page + 1}</span>
        <Button type="button" size="sm" variant="outline" disabled={(page + 1) * pageSize >= list.data.total || list.isFetching || !!active}
          onClick={() => setPage(current => current + 1)}>Далее</Button>
      </nav> : null}
    </> : null}
  </div>;
}
