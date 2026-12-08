import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Select } from "../../components/ui/select";
import {
  fetchMailClassification, fetchTicketMailContact, isMailAccessDenied, saveMailClassification,
  saveTicketMailContact, type MailClassification, type MailContactMapping, type TicketMailContact,
} from "./api";
import { describeMailContact, MailContactEditor, mailContactStateLabels } from "./contact-editor";

type Props = { ticketId: string; requiresTriage: boolean; canRead: boolean; canEdit: boolean; canClassify: boolean };

export function TicketMailIntake({ ticketId, requiresTriage, canRead, canEdit, canClassify }: Props) {
  const queryClient = useQueryClient();
  const [editor, setEditor] = useState<"contact" | "classification" | null>(null);
  const [feedback, setFeedback] = useState("");
  const contactKey = ["ticket-mail-contact", ticketId] as const;
  const query = useQuery({
    queryKey: contactKey,
    queryFn: ({ signal }) => fetchTicketMailContact(ticketId, signal),
    enabled: canRead,
    retry: false,
  });
  const data = canRead ? query.data : undefined;
  const contact = data?.contact;
  const canEditContact = canEdit && !!contact && data?.can_edit_contact === true;
  const activeEditor = (editor === "contact" && canEditContact) || (editor === "classification" && canClassify)
    ? editor : null;
  const loadError = canRead && query.isError;
  const denied = loadError && isMailAccessDenied(query.error);
  const triage = data?.requires_triage ?? requiresTriage;
  const save = useMutation({
    mutationFn: (mapping: MailContactMapping) => saveTicketMailContact(ticketId, mapping),
    onSuccess: data => {
      queryClient.setQueryData(contactKey, data);
      void queryClient.invalidateQueries({ queryKey: ["mail-intake", "contacts"] });
      void queryClient.invalidateQueries({ queryKey: ["tickets-workspace-queue"] });
      setEditor(null);
      setFeedback("Контакт сохранён.");
    },
  });

  function classificationSaved() {
    queryClient.setQueryData<TicketMailContact>(contactKey, current => current && ({ ...current, requires_triage: false }));
    void queryClient.invalidateQueries({ queryKey: contactKey });
    void queryClient.invalidateQueries({ queryKey: ["tickets-workspace-queue"] });
    void queryClient.invalidateQueries({ queryKey: ["tickets-workspace", ticketId] });
    void queryClient.invalidateQueries({ queryKey: ["tickets-workspace-timeline", ticketId] });
    setEditor(null);
    setFeedback("Классификация сохранена.");
  }

  return <section aria-label="Почтовое обращение"
    className="mb-2 min-w-0 shrink-0 space-y-2 rounded-xl border border-border bg-white px-3 py-2 text-sm text-slate-950">
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <strong>Источник · Почта</strong>
      {triage ? <Badge tone="warning">Требует разбора</Badge> : null}
      {data?.sender_authenticated === false && !denied ? <Badge tone="warning">Подлинность отправителя не подтверждена</Badge> : null}
      {contact && !denied ? <span className="break-all">{contact.email}</span> : null}
    </div>
    {query.isLoading ? <p role="status">Загружаем отправителя…</p> : null}
    {loadError ? <p role="alert" className="text-rose-700">
      {denied ? "Недостаточно прав для просмотра отправителя." : "Не удалось загрузить отправителя."}
      {!denied ? <button className="ml-1 underline" type="button" onClick={() => void query.refetch()}>Повторить</button> : null}
    </p> : null}
    {contact && !denied ? <p className="break-words text-slate-700">
      {mailContactStateLabels[contact.state]}{describeMailContact(contact) ? <> · <span>{describeMailContact(contact)}</span></> : null}
    </p> : null}
    {data && !contact && !denied ? <p>Почтовый контакт отсутствует.</p> : null}
    {(canEditContact || canClassify) && !loadError && !activeEditor ? <div className="flex flex-wrap gap-2">
      {canEditContact && contact ? <Button type="button" size="sm" variant="outline"
        onClick={() => { save.reset(); setFeedback(""); setEditor("contact"); }}>
        {contact.state === "pending" ? "Сопоставить отправителя" : "Изменить почтовый контакт"}
      </Button> : null}
      {canClassify && data ? <Button type="button" size="sm" variant={triage ? "primary" : "outline"}
        onClick={() => { setFeedback(""); setEditor("classification"); }}>
        {triage ? "Классифицировать обращение" : "Изменить классификацию"}
      </Button> : null}
    </div> : null}
    {!loadError && activeEditor ? <div className="max-h-[36vh] min-w-0 overflow-y-auto">
      {activeEditor === "contact" && contact ? <MailContactEditor key={contact.id} contact={contact}
        canManageState={data?.can_manage_contact_state === true}
        saving={save.isPending} error={save.error} onCancel={() => setEditor(null)} onSave={mapping => save.mutate(mapping)} /> : null}
      {activeEditor === "classification" ? <ClassificationEditor ticketId={ticketId}
        onCancel={() => setEditor(null)} onSave={classificationSaved} /> : null}
    </div> : null}
    {feedback ? <p className="text-emerald-700" role="status">{feedback}</p> : null}
  </section>;
}

function ClassificationEditor({ ticketId, onCancel, onSave }: {
  ticketId: string; onCancel: () => void; onSave: () => void;
}) {
  const options = useQuery({
    queryKey: ["ticket-mail-classification", ticketId],
    queryFn: ({ signal }) => fetchMailClassification(ticketId, signal),
    retry: false,
  });
  return <section className="min-w-0 space-y-2">
    {options.isPending ? <p role="status">Загружаем каталог услуг…</p> : null}
    {options.isError ? <p className="text-rose-700" role="alert">
      {isMailAccessDenied(options.error) ? "Недостаточно прав для классификации обращения." : "Не удалось загрузить каталог услуг."}
      {!isMailAccessDenied(options.error) ? <button type="button" className="ml-1 underline" onClick={() => void options.refetch()}>Повторить</button> : null}
    </p> : null}
    {options.data?.offerings.length ? <ClassificationForm ticketId={ticketId} data={options.data} onCancel={onCancel} onSave={onSave} /> : <>
      {options.data ? <p>В каталоге нет доступных вариантов услуг.</p> : null}
      <Button type="button" size="sm" variant="outline" onClick={onCancel}>Отмена</Button>
    </>}
  </section>;
}

function ClassificationForm({ ticketId, data, onCancel, onSave }: {
  ticketId: string; data: MailClassification; onCancel: () => void; onSave: () => void;
}) {
  const queryClient = useQueryClient();
  const [offering, setOffering] = useState(data.offering_id ?? "");
  const save = useMutation({
    mutationFn: (offeringId: string) => saveMailClassification(ticketId, offeringId),
    onSuccess: updated => {
      queryClient.setQueryData(["ticket-mail-classification", ticketId], updated);
      onSave();
    },
  });
  const ready = offering !== data.offering_id && data.offerings.some(option => option.offering_id === offering);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (ready && !save.isPending) save.mutate(offering);
  }

  return <form className="space-y-2" aria-label="Классификация почтового обращения" onSubmit={submit}>
    <label className="block min-w-0 space-y-1">
      <span>Вариант услуги</span>
      <Select autoFocus className="block w-full" value={offering} disabled={save.isPending} onChange={event => setOffering(event.target.value)}>
        <option value="">Выберите вариант услуги</option>
        {data.offerings.map(option => <option key={option.offering_id} value={option.offering_id}>
          {option.service_label ? `${option.service_label} · ` : ""}{option.label}
        </option>)}
      </Select>
    </label>
    {save.isError ? <p role="alert" className="text-rose-700">{isMailAccessDenied(save.error)
      ? "Недостаточно прав для классификации обращения." : "Не удалось сохранить классификацию. Проверьте вариант услуги и повторите."}</p> : null}
    <div className="flex flex-wrap gap-2">
      <Button type="submit" size="sm" disabled={save.isPending || !ready}>
        {save.isPending ? "Сохраняем…" : "Сохранить классификацию"}
      </Button>
      <Button type="button" size="sm" variant="outline" disabled={save.isPending} onClick={onCancel}>Отмена</Button>
    </div>
  </form>;
}
