import { useDeferredValue, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";

import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Select } from "../../components/ui/select";
import {
  isMailAccessDenied, MailIntakeApiError, searchMailDirectory, type MailContact, type MailContactMapping,
  type MailContactState, type MailContactTarget,
} from "./api";

export const mailContactStateLabels: Record<MailContactState, string> = {
  pending: "Ожидает проверки",
  mapped: "Сопоставлен",
  blocked: "Заблокирован",
};

const targetLabels: Record<MailContactTarget, string> = {
  person: "Сотрудник из реестра",
  external: "Внешний контакт",
  organization: "Организация или команда",
};

export function describeMailContact(contact: MailContact) {
  return [contact.display_name, contact.organization, contact.department].filter(Boolean).join(" · ")
    || (contact.target_kind ? targetLabels[contact.target_kind] : null);
}

function contactSaveError(error: unknown) {
  if (isMailAccessDenied(error)) return "Недостаточно прав для изменения контакта.";
  if (error instanceof MailIntakeApiError && error.code === "MAIL_CONTACT_SCOPE_CONFLICT") {
    return "У контакта уже есть обращения с другой областью доступа. Измените сопоставление в пределах той же области.";
  }
  return "Не удалось сохранить контакт. Проверьте данные и повторите.";
}

type EditorProps = {
  contact: MailContact;
  canManageState: boolean;
  saving: boolean;
  error: unknown;
  onSave: (mapping: MailContactMapping) => void;
  onCancel: () => void;
};

export function MailContactEditor({ contact, canManageState, saving, error, onSave, onCancel }: EditorProps) {
  const [selectedState, setSelectedState] = useState(contact.state);
  const state = canManageState ? selectedState : "mapped";
  const [kind, setKind] = useState<MailContactTarget | "">(contact.target_kind ?? "");
  const [person, setPerson] = useState({
    id: contact.person_id ?? "",
    label: contact.display_name ?? "Сотрудник из реестра",
  });
  const [name, setName] = useState(contact.target_kind === "person" ? "" : contact.display_name ?? "");
  const [organization, setOrganization] = useState(contact.target_kind === "person" ? "" : contact.organization ?? "");
  const [department, setDepartment] = useState(contact.target_kind === "person" ? "" : contact.department ?? "");
  const [personSearch, setPersonSearch] = useState("");
  const deferredSearch = useDeferredValue(personSearch.trim());
  const needsPerson = state === "mapped" && kind === "person";
  const people = useQuery({
    queryKey: ["mail-contact-directory", deferredSearch],
    queryFn: ({ signal }) => searchMailDirectory(deferredSearch, signal),
    enabled: needsPerson && !person.id && deferredSearch.length >= 2,
    retry: false,
  });
  const showResults = !person.id && personSearch.trim() === deferredSearch && deferredSearch.length >= 2;
  const ready = state !== "mapped" || (
    kind === "person" ? !!person.id : kind === "external" || (kind === "organization" && !!organization.trim())
  );

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving || !ready) return;
    const target = state === "mapped" && kind ? kind : null;
    const manual = target === "external" || target === "organization";
    onSave({
      state,
      target_kind: target,
      display_name: manual ? name.trim() || null : null,
      person_id: target === "person" ? person.id : null,
      organization: manual ? organization.trim() || null : null,
      department: manual ? department.trim() || null : null,
    });
  }

  return <form aria-label="Настройка почтового контакта" onSubmit={submit}
    className="min-w-0 space-y-3 rounded-xl border border-border bg-white p-3 text-sm text-slate-950">
    <h4 className="font-semibold">Настройка контакта <span className="break-all">{contact.email}</span></h4>
    <p className="text-slate-600">Сопоставление помогает определить отправителя. Доступ к истории подтверждается отдельно.</p>
    {canManageState ? <label className="block space-y-1">
      <span>Состояние</span>
      <Select autoFocus className="block w-full" value={state} disabled={saving}
        onChange={event => {
          const value = event.target.value as MailContactState;
          setSelectedState(value);
          if (value !== "mapped") setKind("");
        }}>
        {Object.entries(mailContactStateLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </Select>
    </label> : <p className="text-slate-600">Состояние после сохранения · <strong>{mailContactStateLabels.mapped}</strong></p>}
    {state === "mapped" ? <label className="block space-y-1">
      <span>Тип контакта</span>
      <Select autoFocus={!canManageState} className="block w-full" value={kind} disabled={saving} onChange={event => setKind(event.target.value as MailContactTarget | "")}>
        <option value="">Выберите тип</option>
        {Object.entries(targetLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </Select>
    </label> : null}
    {needsPerson ? <div className="space-y-2">
      {person.id ? <div className="flex flex-wrap items-center gap-2">
        <p>Выбран сотрудник <strong>{person.label}</strong></p>
        <Button type="button" size="sm" variant="outline" disabled={saving}
          onClick={() => { setPerson({ id: "", label: "" }); setPersonSearch(""); }}>Изменить выбор</Button>
      </div> : <label className="block space-y-1">
        <span>Найти сотрудника</span>
        <Input type="search" className="block w-full" value={personSearch} maxLength={120} disabled={saving}
          onChange={event => setPersonSearch(event.target.value)} />
      </label>}
      {!person.id && personSearch.trim().length < 2 ? <p className="text-slate-600">Введите минимум два символа имени или фамилии.</p> : null}
      {showResults && people.isPending ? <p role="status">Ищем в реестре…</p> : null}
      {showResults && people.isError ? <p role="alert" className="text-rose-700">Не удалось найти сотрудников. <button className="underline" type="button" onClick={() => void people.refetch()}>Повторить</button></p> : null}
      {showResults && people.data?.people.length === 0 ? <p role="status">Сотрудники не найдены.</p> : null}
      {showResults && people.data?.people.length ? <ul aria-label="Найденные сотрудники" className="space-y-1">
        {people.data.people.map(item => <li key={item.person_id}>
          <Button type="button" size="sm" variant="outline" disabled={saving} className="h-auto max-w-full whitespace-normal text-left"
            onClick={() => setPerson({ id: item.person_id, label: item.display_name })}>
            {[item.display_name, item.department, item.organization].filter(Boolean).join(" · ")}
          </Button>
        </li>)}
      </ul> : null}
    </div> : null}
    {state === "mapped" && (kind === "external" || kind === "organization") ? <div className="grid gap-3 sm:grid-cols-2">
      <label className="block min-w-0 space-y-1">
        <span>Отображаемое имя</span>
        <Input className="block w-full" maxLength={200} value={name} disabled={saving} onChange={event => setName(event.target.value)} />
      </label>
      <label className="block min-w-0 space-y-1">
        <span>Организация</span>
        <Input className="block w-full" required={kind === "organization"} maxLength={200} value={organization} disabled={saving} onChange={event => setOrganization(event.target.value)} />
      </label>
      <label className="block min-w-0 space-y-1">
        <span>Подразделение</span>
        <Input className="block w-full" maxLength={200} value={department} disabled={saving} onChange={event => setDepartment(event.target.value)} />
      </label>
    </div> : null}
    {error ? <p role="alert" className="text-rose-700">{contactSaveError(error)}</p> : null}
    <div className="flex flex-wrap gap-2">
      <Button type="submit" size="sm" disabled={saving || !ready}>{saving ? "Сохраняем…" : "Сохранить контакт"}</Button>
      <Button type="button" size="sm" variant="outline" disabled={saving} onClick={onCancel}>Отмена</Button>
    </div>
  </form>;
}
