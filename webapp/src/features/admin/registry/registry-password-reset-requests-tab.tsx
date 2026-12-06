import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Button } from "../../../components/ui/button";
import { fieldClass, labelClass } from "../../users/model";
import { completeAdminPasswordResetRequest, fetchAdminPasswordResetRequests, type AdminPasswordResetRequest } from "../api";
import { formatDateTime } from "./registry-utils";

const queryKey = "admin-registry-password-reset-requests";

type Props = { personId?: string; userLogin?: string; selectedLogin?: string; accountLogins?: string[] };

const usersPath = "/app/admin/users";

function ResetForm({ request, manualMatch, onSaved }: {
  request: AdminPasswordResetRequest; manualMatch?: boolean; onSaved: (login: string) => void;
}) {
  const client = useQueryClient();
  const [password, setPassword] = useState("");
  const [reason, setReason] = useState("");
  const login = request.target_login ?? "";
  const mutation = useMutation({
    mutationFn: () => completeAdminPasswordResetRequest(request.request_id, {
      password, reason: reason.trim(), target_login: login, person_id: request.person_id ?? undefined,
      ...(manualMatch ? { manual_match: true } : {}),
    }),
    onSuccess: () => {
      setPassword("");
      setReason("");
      onSaved(login);
      client.setQueriesData<{ items: AdminPasswordResetRequest[] }>({ queryKey: [queryKey] }, (data) =>
        data && { items: data.items.filter((item) => item.request_id !== request.request_id) },
      );
      void client.invalidateQueries({ queryKey: [queryKey] });
    },
  });
  return <form className="space-y-3 rounded-xl border border-border p-4" onSubmit={(event) => {
    event.preventDefault();
    if (login && password.trim() && reason.trim() && !mutation.isPending) mutation.mutate();
  }}>
    <div className="text-sm">
      <p className="break-all font-medium text-slate-950">Логин для входа — {login}</p>
      <p className="mt-1 break-all text-slate-600">В заявке указано {request.login} · {formatDateTime(request.requested_at)}</p>
      <p className="mt-1 text-slate-600">Подтвердите личность заявителя перед сменой пароля.</p>
    </div>
    <div className="grid gap-3 sm:grid-cols-2">
      <label className={labelClass}>Новый пароль
        <input autoComplete="new-password" className={fieldClass} disabled={mutation.isPending}
          onChange={(event) => setPassword(event.target.value)} required type="password" value={password} />
      </label>
      <label className={labelClass}>Причина
        <input className={fieldClass} disabled={mutation.isPending} maxLength={500}
          onChange={(event) => setReason(event.target.value)} required value={reason} />
      </label>
    </div>
    {mutation.isError ? <p role="alert" className="text-sm text-rose-700">{mutation.error.message}</p> : null}
    <Button disabled={!login || !password.trim() || !reason.trim() || mutation.isPending}
      leadingIcon={<KeyRound aria-hidden="true" className="h-4 w-4" />} size="sm" type="submit">
      {mutation.isPending ? "Сохраняем…" : "Сохранить пароль"}
    </Button>
  </form>;
}

export function RegistryPasswordResetRequestsTab({ personId, userLogin, selectedLogin, accountLogins = [] }: Props = {}) {
  const [params] = useSearchParams();
  const linkedRequestId = params.get("reset_request");
  const unmatchedRequestId = personId ? params.get("unmatched_reset") : null;
  const [manualChoice, setManualChoice] = useState<{ requestId: string; login: string }>();
  const manualLogin = manualChoice?.requestId === unmatchedRequestId ? manualChoice.login : "";
  const [selection, setSelection] = useState<{ linkedRequestId: string | null; requestId: string }>();
  const [savedLogin, setSavedLogin] = useState<string>();
  const requests = useQuery({
    queryKey: [queryKey, personId, userLogin, unmatchedRequestId],
    queryFn: () => fetchAdminPasswordResetRequests("pending", unmatchedRequestId
      ? { request_id: unmatchedRequestId }
      : { person_id: personId, user_login: userLogin }),
    retry: false,
    refetchInterval: 15_000,
  });
  if (requests.isPending) return <p role="status" className="text-sm text-slate-500">Загружаем заявки на смену пароля…</p>;
  if (requests.isError) return <div role="alert" className="space-y-2 text-sm text-rose-700">
    <p>{requests.error.message}</p>
    <Button variant="outline" size="sm" onClick={() => void requests.refetch()}>Повторить загрузку</Button>
  </div>;
  if (unmatchedRequestId) {
    const request = requests.data.items.find((item) => item.request_id === unmatchedRequestId && item.manual_match_allowed);
    const choosePath = `${usersPath}?${new URLSearchParams({ choose_for_reset: unmatchedRequestId })}`;
    return <div className="space-y-3">
      {savedLogin ? <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">Пароль для {savedLogin} изменён. Заявка закрыта.</p>
        : request ? <>
          <p className="break-all text-sm text-slate-600">В заявке указана почта {request.login}. Подтвердите личность заявителя и выберите его логин.</p>
          {accountLogins.length ? <label className={labelClass}>Логин для смены пароля
            <select className={fieldClass} value={manualLogin} onChange={(event) => setManualChoice({ requestId: unmatchedRequestId, login: event.target.value })}>
              <option value="">Выберите логин</option>
              {accountLogins.map((login) => <option key={login} value={login}>{login}</option>)}
            </select>
          </label> : <p className="text-sm text-slate-600">В карточке нет действующей учётной записи.</p>}
          {manualLogin && accountLogins.includes(manualLogin) ? <ResetForm key={`${unmatchedRequestId}:${manualLogin}`} manualMatch
            request={{ ...request, target_login: manualLogin, person_id: personId }} onSaved={setSavedLogin} /> : null}
          <Link className="text-sm font-medium text-brand-700 underline" to={choosePath}>Выбрать другого пользователя</Link>
        </> : <p role="status" className="text-sm text-slate-600">Заявка больше недоступна для ручного сопоставления.</p>}
    </div>;
  }
  const preferredLogin = linkedRequestId ? undefined : selectedLogin;
  const items = requests.data.items.filter((item) => personId ? item.person_id === personId && item.target_login && (!preferredLogin || item.target_login === preferredLogin)
    : userLogin ? !item.person_id && item.target_login === userLogin : true);
  const selectedId = selection?.linkedRequestId === linkedRequestId ? selection.requestId : linkedRequestId;
  const selected = items.find((item) => item.request_id === selectedId) ?? items[0];
  return <div className="min-w-0 space-y-3">
    {savedLogin ? <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">Пароль для {savedLogin} изменён. Заявка закрыта.</p> : null}
    {!items.length ? <p className="rounded-lg border border-dashed border-border p-4 text-sm text-slate-600">Ожидающих заявок на смену пароля нет.</p>
      : personId || userLogin ? <>
        {items.length > 1 ? <label className={labelClass}>Выберите заявку
          <select className={fieldClass} value={selected.request_id} onChange={(event) => { setSelection({ linkedRequestId, requestId: event.target.value }); setSavedLogin(undefined); }}>
            {items.map((item) => <option key={item.request_id} value={item.request_id}>{item.target_login} · {item.login} · {formatDateTime(item.requested_at)}</option>)}
          </select>
        </label> : null}
        <ResetForm key={`${selected.request_id}:${selected.target_login}`} request={selected} onSaved={setSavedLogin} />
      </> : <ul className="divide-y divide-border rounded-xl border border-border">
        {items.map((item) => {
          const target = new URLSearchParams({ card_tab: "password_reset", reset_request: item.request_id });
          if (item.person_id) target.set("person", item.person_id);
          else if (item.target_login) target.set("login", item.target_login);
          return <li key={item.request_id} className="flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
            <div className="min-w-0"><p className="break-all font-medium">{item.login}</p><p className="text-slate-500">{formatDateTime(item.requested_at)}</p></div>
            {item.target_login ? <Link className="break-all font-medium text-brand-700 underline" to={`${usersPath}?${target}`}>Открыть карточку · {item.target_login}</Link>
              : item.manual_match_allowed ? <Link className="font-medium text-brand-700 underline"
                to={`${usersPath}?${new URLSearchParams({ choose_for_reset: item.request_id })}`}>Выбрать пользователя</Link>
                : <p className="text-amber-800">Учётная запись не определена. Уточните логин у заявителя.</p>}
          </li>;
        })}
      </ul>}
  </div>;
}
