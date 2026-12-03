
import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { mailRequest } from "../auth/mail-api";
import { useSessionCapabilities } from "../auth/use-session-capabilities";

type MailSettings = {
  enabled: boolean;
  email: string | null;
  confirmed: boolean;
  blocked: boolean;
  ticket_mail_available: boolean;
  ticket_notifications: boolean;
};

const path = "/api/web/profile/mail";

export function EmailSettings({ login }: { login: string }) {
  const capabilities = useSessionCapabilities();
  return capabilities?.mail_recovery_enabled ? <EnabledEmailSettings login={login} /> : null;
}

function EnabledEmailSettings({ login }: { login: string }) {
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ["profile-mail", login], queryFn: () => mailRequest<MailSettings>(path), retry: false,
  });
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [failed, setFailed] = useState(false);

  async function update(data: object, text: string) {
    setBusy(true);
    setFailed(false);
    try {
      await mailRequest(path, data);
      await refetch();
      setFeedback(text);
    } catch (error) {
      setFailed(true);
      setFeedback(error instanceof Error ? error.message : "Не удалось сохранить настройки почты.");
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const button = (event.nativeEvent as SubmitEvent).submitter;
    const revoke = button?.getAttribute("value") === "revoke";
    const password = values.get("password");
    const email = values.get("email");
    const passwordInput = form.elements.namedItem("password");
    if (passwordInput instanceof HTMLInputElement) passwordInput.value = "";
    void update(
      revoke ? { action: "revoke", password } : { action: "set", email, password },
      revoke ? "Адрес удалён." : "Если адрес требует подтверждения, проверьте почту.",
    );
  }

  if (data?.enabled === false) return null;
  return <section className="rounded-panel border border-border bg-white p-5 space-y-4" aria-labelledby="email-settings-title">
    <h2 id="email-settings-title" className="text-lg font-semibold">Почта для восстановления и уведомлений</h2>
    {isPending ? <p role="status">Загружаем настройки почты…</p> : null}
    {isError ? <p role="alert">Не удалось загрузить настройки почты. <Button type="button" variant="outline" onClick={() => void refetch()}>Повторить</Button></p> : null}
    {data?.enabled ? <>
      {data.email ? <p>{data.email} · {data.blocked ? "Доставка приостановлена" : data.confirmed ? "Подтверждён" : "Ожидает подтверждения"}</p> : null}
      <form className="max-w-md space-y-3" onSubmit={submit}>
        <label className="block space-y-2">Адрес почты<Input key={data.email ?? ""} name="email" type="email" autoComplete="email" maxLength={254} defaultValue={data.email ?? ""} required /></label>
        <label className="block space-y-2">Текущий пароль<Input name="password" type="password" autoComplete="current-password" maxLength={1024} required /></label>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={busy}>{data.email && !data.confirmed ? "Повторить подтверждение" : "Подтвердить адрес"}</Button>
          {data.email ? <Button type="submit" formNoValidate value="revoke" variant="outline" disabled={busy}>Удалить адрес</Button> : null}
        </div>
      </form>
      {data.ticket_mail_available && data.confirmed && !data.blocked ? <label className="flex items-start gap-2">
        <input type="checkbox" className="mt-1" checked={data.ticket_notifications} disabled={busy}
          onChange={event => void update({ action: "notifications", enabled: event.target.checked }, "Настройка сохранена.")} />
        Письма о создании и изменении статуса моих обращений
      </label> : null}
    </> : null}
    {feedback ? <p role={failed ? "alert" : "status"}>{feedback}</p> : null}
  </section>;
}
