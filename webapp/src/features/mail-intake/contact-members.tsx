import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { fetchMailContactMembers, isMailAccessDenied, saveMailContactMembers, type MailContact } from "./api";

export function MailContactMembers({ contact, onClose }: { contact: MailContact; onClose: () => void }) {
  const members = useQuery({
    queryKey: ["mail-contact-members", contact.id],
    queryFn: ({ signal }) => fetchMailContactMembers(contact.id, signal),
    retry: false,
  });
  return <section aria-label="Доступ к истории почтовых обращений" className="space-y-3 rounded-xl border border-border p-3">
    <h4 className="font-semibold">Доступ к истории <span className="break-all">{contact.email}</span></h4>
    <p className="text-sm text-slate-600">Указанные учётные записи смогут видеть обращения с общего адреса в личном кабинете.</p>
    {members.isPending ? <p role="status">Загружаем список доступа…</p> : null}
    {members.isError ? <p role="alert" className="text-rose-700">
      {isMailAccessDenied(members.error) ? "Недостаточно прав для просмотра доступа." : "Не удалось загрузить список доступа."}
      {!isMailAccessDenied(members.error) ? <button className="ml-1 underline" type="button" onClick={() => void members.refetch()}>Повторить</button> : null}
    </p> : null}
    {members.data ? <MemberEditor contactId={contact.id} initialLogins={members.data.logins} onClose={onClose} />
      : <Button type="button" size="sm" variant="outline" onClick={onClose}>Закрыть</Button>}
  </section>;
}

function MemberEditor({ contactId, initialLogins, onClose }: {
  contactId: MailContact["id"]; initialLogins: string[]; onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [logins, setLogins] = useState(initialLogins);
  const [login, setLogin] = useState("");
  const save = useMutation({
    mutationFn: (updated: string[]) => saveMailContactMembers(contactId, updated),
    onSuccess: data => {
      queryClient.setQueryData(["mail-contact-members", contactId], data);
      setLogins(data.logins);
    },
  });
  const cleanLogin = login.trim().toLowerCase();
  const validLogin = logins.length < 100 && !!cleanLogin && !logins.some(value => value.trim().toLowerCase() === cleanLogin);
  const changed = logins.length !== initialLogins.length || logins.some(value => !initialLogins.includes(value));

  function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!validLogin || save.isPending) return;
    save.reset();
    setLogins(current => [...current, cleanLogin]);
    setLogin("");
  }

  return <div className="space-y-3 text-sm">
    {logins.length ? <ul aria-label="Учётные записи с доступом" className="space-y-1">
      {logins.map(value => <li className="flex flex-wrap items-center gap-2" key={value}>
        <span className="break-all">{value}</span>
        <Button type="button" variant="outline" size="sm" disabled={save.isPending} aria-label={`Убрать доступ ${value}`}
          onClick={() => { save.reset(); setLogins(current => current.filter(item => item !== value)); }}>Убрать</Button>
      </li>)}
    </ul> : <p>Список доступа пуст.</p>}
    <form className="flex flex-wrap items-end gap-2" onSubmit={add}>
      <label className="block min-w-0 space-y-1">
        <span>Логин учётной записи</span>
        <Input className="block max-w-full" value={login} maxLength={100} autoComplete="off" disabled={save.isPending}
          onChange={event => setLogin(event.target.value)} />
      </label>
      <Button type="submit" variant="outline" size="sm" disabled={save.isPending || !validLogin}>Добавить в список</Button>
    </form>
    {save.isError ? <p role="alert" className="text-rose-700">{isMailAccessDenied(save.error)
      ? "Недостаточно прав для изменения доступа." : "Не удалось сохранить доступ. Проверьте логины и повторите."}</p> : null}
    {save.isSuccess ? <p role="status">Список доступа сохранён.</p> : null}
    <div className="flex flex-wrap gap-2">
      <Button type="button" size="sm" disabled={save.isPending || !changed || !!cleanLogin}
        onClick={() => save.mutate(logins)}>{save.isPending ? "Сохраняем…" : "Сохранить доступ"}</Button>
      <Button type="button" size="sm" variant="outline" disabled={save.isPending} onClick={onClose}>Закрыть</Button>
    </div>
  </div>;
}
