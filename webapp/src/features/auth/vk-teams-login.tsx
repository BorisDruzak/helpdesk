import { type FormEvent, useEffect, useState } from "react";

import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";

const AUTH_API = "/api/web/session/vk-teams";
const VK_TEAMS_WEB_MESSENGER = "https://app.workspace.vk.ru/messenger";
const VK_TEAMS_LINK_CLASS = "block w-fit text-sm font-semibold text-brand-700 underline underline-offset-2";
export const VK_TEAMS_LOGIN_PATH = "/app/login?vk_teams=1";
const ERROR_TEXT: Record<string, string> = {
  VK_LOGIN_EXPIRED: "Ссылка истекла, уже использована или открыта в другом браузере. Запросите новую ссылку командой /login в боте.",
  VK_ACCOUNT_MISMATCH: "Этот профиль VK Teams связан с другой учётной записью Helpdesk.",
  VK_LINK_UNAVAILABLE: "Не удалось привязать этот профиль. Проверьте текущую привязку или обратитесь в поддержку.",
  VK_ROLE_UNAVAILABLE: "Этот способ доступен в кабинете сотрудника.",
  VK_EXISTING_LOGIN_REQUIRED: "Войдите в Helpdesk привычным способом, затем подтвердите привязку.",
  RATE_LIMITED: "Слишком много попыток. Подождите минуту.",
};

async function vkRequest<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, { credentials: "same-origin", cache: "no-store", ...options });
  const payload = await response.json() as { status: string; data: T; error_code?: string };
  if (!response.ok || payload.status !== "success") {
    throw new Error(payload.error_code ?? "VK_TEAMS_UNAVAILABLE");
  }
  return payload.data;
}

function post<T>(name: string, proof?: { fragment: string } | { confirmation_id: string }): Promise<T> {
  return vkRequest<T>(`${AUTH_API}/${name}`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(proof ?? {}),
  });
}

export function VkTeamsLoginButton({ label = "Войти через VK Teams" }: { label?: string } = {}) {
  const [expanded, setExpanded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [botUrl, setBotUrl] = useState<URL | null>(null);
  const [error, setError] = useState(false);

  async function toggleOptions() {
    setExpanded(!expanded);
    if (expanded) return;

    setBotUrl(null);
    setError(false);
    setLoading(true);
    try {
      const data = await post<{ bot_url: string }>("start");
      const url = new URL(data.bot_url);
      if (url.origin !== "https://teams.vk.com" || !/^\/profile\/\d+$/.test(url.pathname)) {
        throw new Error("invalid_bot_url");
      }
      setBotUrl(url);
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }

  return <div className="space-y-2">
    <Button className="w-full" variant="outline" type="button" aria-expanded={expanded} disabled={loading}
      onClick={() => void toggleOptions()}>
      {label}
    </Button>
    {expanded ? <div className="space-y-2 rounded-xl border border-border px-4 py-3 text-left">
      <a className={VK_TEAMS_LINK_CLASS} href={VK_TEAMS_WEB_MESSENGER} target="_blank" rel="noopener noreferrer">
        Открыть VK Teams в браузере
      </a>
      <p className="text-sm">
        {botUrl ? <>Найдите бота по ID <strong>{botUrl.pathname.split("/").at(-1)}</strong></> : "Найдите бота Helpdesk"} и
        отправьте <code>/login</code> в личном чате. Откройте ссылку из сообщения бота, чтобы подтвердить вход.
      </p>
      {loading ? <p role="status" className="text-sm">Готовим ссылку для приложения…</p> : null}
      {error ? <p role="alert" className="text-sm text-rose-700">Не удалось подготовить ссылку для приложения VK Teams.</p> : null}
      {botUrl ? <a className={VK_TEAMS_LINK_CLASS} href={botUrl.href} target="_blank" rel="noopener noreferrer">
        Открыть приложение VK Teams
      </a> : null}
    </div> : null}
  </div>;
}

type LoginPreview = {
  mode: "confirm" | "existing_login_required";
  confirmation_id: string;
  vk_user_id: string;
  user_login: string | null;
};

export function VkTeamsConfirmPage({ onLoginPage = false }: { onLoginPage?: boolean } = {}) {
  return <main className="flex min-h-screen items-center justify-center bg-app px-4 py-8">
    <VkTeamsConfirmation context={onLoginPage ? "authenticated" : "legacy"} />
  </main>;
}

export function VkTeamsConfirmation({ context }: { context: "legacy" | "login" | "authenticated" }) {
  const legacy = context === "legacy";
  const [fragment, setFragment] = useState(() => legacy ? window.location.hash : "");
  const [preview, setPreview] = useState<LoginPreview | null>(null);
  const [phase, setPhase] = useState<"code" | "loading" | "ready" | "submitting" | "error">("loading");
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (legacy && window.location.hash) window.history.replaceState(window.history.state, "", window.location.pathname);
    let current = true;
    void post<LoginPreview>("inspect", fragment ? { fragment } : undefined).then(data => {
      if (!current) return;
      setPreview(data);
      setPhase("ready");
    }).catch((reason: unknown) => {
      if (!current) return;
      const code = reason instanceof Error ? reason.message : "";
      if (legacy && !fragment && code === "VK_LOGIN_INVALID") {
        setPhase("code");
        return;
      }
      setError(!legacy && code === "VK_LOGIN_INVALID"
        ? "Откройте свежую ссылку из личного чата с ботом VK Teams."
        : ERROR_TEXT[code] ?? "Не удалось проверить ссылку на вход.");
      setPhase("error");
    });
    return () => { current = false; };
  }, [attempt, fragment, legacy]);

  function checkCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const code = String(new FormData(form).get("code") ?? "").trim();
    const match = /^([0-9a-f]{32})\.([A-Za-z0-9_-]{43})$/.exec(code);
    if (!match) {
      setError("Скопируйте одноразовый код целиком из сообщения бота.");
      return;
    }
    form.reset();
    setPreview(null);
    setFragment(`#intent=${match[1]}&proof=${match[2]}`);
    retry();
  }

  function retry() {
    setError("");
    setPhase("loading");
    setAttempt(value => value + 1);
  }

  async function confirm() {
    if (!preview) return;
    setPhase("submitting");
    try {
      await post("complete", fragment ? { fragment } : { confirmation_id: preview.confirmation_id });
      window.location.replace("/app");
    } catch (reason) {
      const code = reason instanceof Error ? reason.message : "";
      if (code === "VK_EXISTING_LOGIN_REQUIRED") {
        setPreview({ ...preview, mode: "existing_login_required" });
        setPhase("ready");
        return;
      }
      setError(ERROR_TEXT[code] ?? "Не удалось подтвердить вход.");
      setPhase("error");
    }
  }

  const Heading = context === "login" ? "h3" : "h1";
  return (
    <section className="surface-panel w-full max-w-md space-y-4 px-6 py-8" aria-labelledby="vk-login-title">
      <Heading id="vk-login-title" className="text-2xl font-semibold">Вход через VK Teams</Heading>
      {phase === "loading" ? <p role="status">Проверяем ссылку…</p> : null}
      {error ? <p role="alert" className="text-sm text-rose-700">{error}</p> : null}
      {legacy && (phase === "code" || phase === "error") ? <form method="post" className="space-y-3" onSubmit={checkCode}>
        <p id="vk-code-help" className="text-sm">Скопируйте одноразовый код из личного чата с ботом. Чтобы получить новый код, отправьте боту /login.</p>
        <label htmlFor="vk-login-code" className="block text-sm font-medium">Одноразовый код</label>
        <Input id="vk-login-code" name="code" type="password" autoComplete="off" maxLength={76} required
          aria-describedby="vk-code-help" />
        <Button type="submit">Проверить код</Button>
      </form> : null}
      {preview && !error ? <>
        <p className="text-sm">Профиль VK Teams <strong className="break-all">{preview.vk_user_id}</strong></p>
        {preview.user_login ? <p className="text-sm">Учётная запись Helpdesk <strong>{preview.user_login}</strong></p> : null}
        {preview.mode === "existing_login_required" && legacy ? <>
          <p className="text-sm">Войдите в Helpdesk в новой вкладке, затем вернитесь сюда.</p>
          <div className="flex flex-wrap items-center gap-3">
            <a href="/app/login" target="_blank" rel="noopener noreferrer" className="text-sm font-semibold text-brand-700 underline">Открыть страницу входа</a>
            <Button type="button" variant="outline" disabled={phase !== "ready"} onClick={retry}>Я вошёл</Button>
          </div>
        </> : null}
        {preview.mode === "existing_login_required" && !legacy ? <p className="text-sm">
          Войдите в Helpdesk, чтобы подтвердить привязку VK Teams в этой вкладке.
        </p> : null}
        {preview.mode === "confirm" ? <Button type="button" disabled={phase !== "ready"} onClick={() => void confirm()}>
          {phase === "submitting" ? "Подтверждаем…" : "Подтвердить"}
        </Button> : null}
      </> : null}
      {legacy ? <a href="/app/login" className="block text-sm text-brand-700">Вернуться ко входу</a> : null}
      {context === "authenticated" ? <a href="/app" className="block text-sm text-brand-700">Перейти в кабинет</a> : null}
    </section>
  );
}

export type VkTeamsDashboard = {
  enabled: boolean;
  bot_id?: string;
  last_poll_at?: string | null;
  last_error_code?: string | null;
  more_accounts?: boolean;
  more_activity?: boolean;
  accounts: { id: string; user_login: string; linked_at: string; last_login_at: string | null; revoked_at: string | null }[];
  activity: { id: number; at: string; action: string; outcome: string; user_login: string | null; error_code: string | null }[];
};

export function fetchVkTeamsDashboard(accountsPage: number, activityPage: number, signal?: AbortSignal): Promise<VkTeamsDashboard> {
  const query = new URLSearchParams({ accounts_page: String(accountsPage), activity_page: String(activityPage) });
  return vkRequest(`/api/web/admin/vk-teams?${query}`, { signal });
}

export function fetchVkTeamsLink(signal?: AbortSignal) {
  return vkRequest<{ enabled: boolean; connected: boolean; linked_at?: string }>(`${AUTH_API}/link`, { signal });
}

export function revokeVkTeamsLink() {
  return vkRequest<{ enabled: boolean; connected: boolean }>(`${AUTH_API}/link`, { method: "DELETE" });
}
