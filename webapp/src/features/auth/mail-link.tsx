
import { useState, type FormEvent } from "react";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { mailRequest } from "./mail-api";

type MailLink = { kind: "reset" | "confirm"; token: string };
let captured: MailLink | null = null;

export function captureMailLink() {
  const { pathname, search, hash } = window.location;
  if (pathname !== "/app/login" || !/^#mail-(reset|confirm)=/.test(hash)) return;
  const match = /^#mail-(reset|confirm)=([0-9a-f]{32}\.[A-Za-z0-9_-]{43})$/.exec(hash);
  captured = match ? { kind: match[1] === "reset" ? "reset" : "confirm", token: match[2] } : null;
  window.history.replaceState(window.history.state, "", pathname + search);
}

export function pendingMailLink() {
  return captured;
}

export function MailLinkPage({ link }: { link: MailLink }) {
  const [busy, setBusy] = useState(false);
  const [complete, setComplete] = useState(false);
  const [error, setError] = useState("");
  const reset = link.kind === "reset";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const password = values.get("password");
    if (reset && password !== values.get("repeat")) {
      setError("Пароли не совпадают.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await mailRequest("/api/web/session/mail/" + link.kind, {
        token: link.token, ...(reset ? { password } : {}),
      });
      form.reset();
      captured = null;
      setComplete(true);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Не удалось выполнить действие.");
    } finally {
      setBusy(false);
    }
  }

  return <main className="koordinata-login">
    <section className="mx-auto my-auto w-full max-w-md rounded-panel border border-border bg-white p-6 space-y-4">
      <h1 className="text-xl font-semibold">{reset ? "Восстановление пароля" : "Подтверждение почты"}</h1>
      {complete ? <p role="status">{reset ? "Пароль изменён. Войдите с новым паролем." : "Адрес почты подтверждён."}</p> :
        <form className="space-y-4" onSubmit={submit}>
          {reset ? <>
            <label className="block space-y-2">Новый пароль<Input name="password" type="password" autoComplete="new-password" maxLength={1024} required /></label>
            <label className="block space-y-2">Повторите пароль<Input name="repeat" type="password" autoComplete="new-password" maxLength={1024} required /></label>
          </> : <p>Подтвердите владение адресом почты для вашей учётной записи в «Координате».</p>}
          {error ? <p role="alert" className="text-rose-700">{error}</p> : null}
          <Button type="submit" disabled={busy}>{reset ? "Сохранить новый пароль" : "Подтвердить адрес"}</Button>
        </form>}
      <a className="inline-block text-brand-800 underline" href="/app/login">Вернуться ко входу</a>
    </section>
  </main>;
}
