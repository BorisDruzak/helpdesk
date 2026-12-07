import { AppWindow, Eye, EyeOff, LockKeyhole, UserRound } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";

import koordinataEmblem from "../../assets/koordinata-white-gold.svg?no-inline";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { requestPasswordReset, WebSessionApiError } from "./api";
import { mailRequest } from "./mail-api";
import { MailLinkPage, pendingMailLink } from "./mail-link";
import { useSession } from "./session-provider";
import { resolveNextWorkspacePath } from "./workspace-access";
import { useSessionCapabilities } from "./use-session-capabilities";
import { VK_TEAMS_LOGIN_PATH, VkTeamsConfirmation, VkTeamsConfirmPage, VkTeamsLoginButton } from "./vk-teams-login";
import { safeWorktimeContinuation } from "./worktime-navigation";
import "./login-page.css";

function resolveNextPath(nextParam: string | null, session: ReturnType<typeof useSession>["session"]) {
  return resolveNextWorkspacePath(nextParam, session) ?? "/app";
}

function isSafeAppNextPath(value: string | null) {
  return Boolean(value && (value === "/app" || value.startsWith("/app/")) && !value.startsWith("//"));
}

function registerPath(nextParam: string | null) {
  if (!isSafeAppNextPath(nextParam)) {
    return "/app/register";
  }
  const params = new URLSearchParams({ next: nextParam as string });
  return `/app/register?${params.toString()}`;
}

function ssoErrorMessage(code: string | null) {
  switch (code) {
    case "identity_unlinked":
      return "Доменная учётная запись пока не связана с профилем в системе «КООРДИНАТА». Обратитесь к администратору для проверки связи с вашим существующим профилем.";
    case "identity_unavailable":
      return "Вход с этой доменной учётной записью недоступен. Обратитесь к администратору.";
    case "oidc_unavailable":
      return "Сервис доменного входа временно недоступен. Повторите попытку позже или войдите по логину и паролю.";
    case "rate_limited":
      return "Слишком много попыток доменного входа. Подождите минуту и повторите попытку.";
    case "oidc_disabled":
      return "Доменный вход сейчас недоступен. Используйте логин и пароль.";
    case "oidc_authentication_failed":
      return "Не удалось завершить доменный вход. Повторите попытку или войдите по логину и паролю.";
    default:
      return null;
  }
}

export function LoginPage() {
  const [link] = useState(pendingMailLink);
  return link ? <MailLinkPage link={link} /> : <PasswordLoginPage />;
}

function PasswordLoginPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { state } = useLocation();
  const { login, session, status } = useSession();
  const capabilities = useSessionCapabilities();
  const registrationEnabled = capabilities?.self_registration_enabled ?? null;
  const registrationComplete = searchParams.get("registered") === "1";
  const registrationLogin = registrationComplete && typeof state?.registrationLogin === "string" ? state.registrationLogin : "";
  const [loginValue, setLoginValue] = useState(registrationLogin);
  const [passwordValue, setPasswordValue] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [ticketEmailConsent, setTicketEmailConsent] = useState(false);
  const [serverRequiresConsent, setServerRequiresConsent] = useState(Boolean(registrationLogin));
  const showTicketEmailConsent = capabilities?.ticket_email_login_consent_required || serverRequiresConsent;
  const [passwordResetLogin, setPasswordResetLogin] = useState("");
  const [showPasswordReset, setShowPasswordReset] = useState(searchParams.get("forgot_password") === "1");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [passwordResetMessage, setPasswordResetMessage] = useState<string | null>(null);
  const [passwordResetError, setPasswordResetError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isPasswordResetSubmitting, setIsPasswordResetSubmitting] = useState(false);

  const vkTeamsHandoff = searchParams.get("vk_teams") === "1";
  const nextParam = searchParams.get("next");
  const nextPath = resolveNextPath(nextParam, session);
  const continuation = vkTeamsHandoff ? VK_TEAMS_LOGIN_PATH : nextParam;
  const oidcSearch = continuation && (vkTeamsHandoff || safeWorktimeContinuation(continuation))
    ? "?" + new URLSearchParams({ next: continuation }).toString()
    : "";
  const ssoError = ssoErrorMessage(searchParams.get("sso_error"));

  if (status === "authenticated") {
    return vkTeamsHandoff ? <VkTeamsConfirmPage onLoginPage /> : <Navigate replace to={nextPath} />;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage(null);
    setIsSubmitting(true);

    try {
      const nextSession = await login({
        login: loginValue,
        password: passwordValue,
        ...(ticketEmailConsent ? { ticket_email_consent: true } : {})
      });

      navigate(vkTeamsHandoff ? VK_TEAMS_LOGIN_PATH : resolveNextPath(nextParam, nextSession), { replace: true });
    } catch (error) {
      if (error instanceof WebSessionApiError) {
        if (error.errorCode === "TICKET_EMAIL_CONSENT_REQUIRED") setServerRequiresConsent(true);
        setErrorMessage(error.message);
      } else {
        setErrorMessage("Не удалось выполнить вход. Повторите попытку.");
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handlePasswordResetSubmit(event: FormEvent<HTMLFormElement>) {
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const useMail = capabilities?.mail_recovery_enabled && submitter?.getAttribute("value") !== "manual";
    event.preventDefault();
    setPasswordResetMessage(null);
    setPasswordResetError(null);
    const login = passwordResetLogin.trim();
    if (!login) {
      setPasswordResetError("Введите логин для восстановления.");
      return;
    }
    setIsPasswordResetSubmitting(true);
    try {
      if (useMail) {
        await mailRequest("/api/web/session/mail/recovery", { login });
        setPasswordResetMessage("Если для этой учётной записи доступно восстановление по почте, мы отправим ссылку. Если письма нет, обратитесь к администратору.");
      } else {
        await requestPasswordReset(login);
        setPasswordResetMessage("Заявка отправлена администратору.");
      }
    } catch (error) {
      setPasswordResetError(error instanceof Error ? error.message : "Не удалось отправить заявку.");
    } finally {
      setIsPasswordResetSubmitting(false);
    }
  }

  return (
    <main className="koordinata-login">
      <div className="koordinata-login__frame">
        <div className="koordinata-login__brand">
          <div className="koordinata-login__identity">
            <img src={koordinataEmblem} width={320} height={260} alt="" />
            <p className="koordinata-login__name">КООРДИНАТА</p>
            <p className="koordinata-login__tagline">Система поддержки сотрудников</p>
          </div>
        </div>

        <section aria-labelledby="login-title" className="koordinata-login__panel">
          <div className="koordinata-login__content">
            <header>
              <h1 id="login-title">Вход в систему</h1>
              <p>Войдите, чтобы создать обращение или проверить ответ специалиста.</p>
            </header>

            {ssoError ? <p role="alert" className="rounded-[1rem] bg-rose-50 px-4 py-3 text-sm leading-6 text-rose-700">{ssoError}</p> : null}

            {vkTeamsHandoff && status === "anonymous" ? <VkTeamsConfirmation context="login" /> : null}

            <div className="koordinata-login__providers">
              {capabilities?.sso_enabled ? (
                <a className="koordinata-login__primary" href={"/api/web/session/oidc/login" + oidcSearch}>
                  <AppWindow aria-hidden="true" size={20} />
                  Войти через AD
                </a>
              ) : null}
              {capabilities?.vk_teams_enabled && !vkTeamsHandoff ? <VkTeamsLoginButton /> : null}
            </div>
            {capabilities?.sso_enabled ? <p className="koordinata-login__divider">или</p> : null}

            <form className="koordinata-login__form" onSubmit={handleSubmit}>
              {registrationComplete ? (
                <p aria-live="polite" className="rounded-[1rem] bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
                  Аккаунт создан. Войдите, чтобы продолжить настройку доступа.
                </p>
              ) : null}

              <div>
                <label htmlFor="login-username">Логин</label>
                <div className="koordinata-login__field">
                  <UserRound aria-hidden="true" size={20} />
                  <Input
                    id="login-username"
                    autoComplete="username"
                    name="login"
                    onChange={(event) => {
                      setLoginValue(event.target.value);
                      setTicketEmailConsent(false);
                    }}
                    value={loginValue}
                  />
                </div>
              </div>

              <div>
                <label htmlFor="login-password">Пароль</label>
                <div className="koordinata-login__field">
                  <LockKeyhole aria-hidden="true" size={20} />
                  <Input
                    id="login-password"
                    autoComplete="current-password"
                    name="password"
                    onChange={(event) => setPasswordValue(event.target.value)}
                    type={showPassword ? "text" : "password"}
                    value={passwordValue}
                  />
                  <button
                    aria-label={showPassword ? "Скрыть пароль" : "Показать пароль"}
                    className="koordinata-login__password-toggle"
                    onClick={() => setShowPassword((current) => !current)}
                    type="button"
                  >
                    {showPassword ? <EyeOff aria-hidden="true" size={20} /> : <Eye aria-hidden="true" size={20} />}
                  </button>
                </div>
              </div>

              {showTicketEmailConsent ? (
                <div>
                  <label className="koordinata-login__consent">
                    <input
                      aria-describedby="ticket-email-consent-hint"
                      checked={ticketEmailConsent}
                      onChange={(event) => setTicketEmailConsent(event.target.checked)}
                      type="checkbox"
                    />
                    <span>Принимаю служебные уведомления по своим заявкам</span>
                  </label>
                  <p id="ticket-email-consent-hint" className="text-sm text-slate-600">
                    Обязательно для входа заявителя по паролю. Письма отправляются на подтверждённый адрес.
                  </p>
                </div>
              ) : null}

              {errorMessage ? (
                <p aria-live="polite" className="rounded-[1rem] bg-rose-50 px-4 py-3 text-sm text-rose-700">
                  {errorMessage}
                </p>
              ) : null}

              <Button className="koordinata-login__primary koordinata-login__submit" disabled={isSubmitting} size="lg" type="submit">
                {isSubmitting ? "Входим..." : "Войти"}
              </Button>
            </form>

            <div className="space-y-3 text-sm text-slate-600">
              <div className="koordinata-login__links">
                <button
                  aria-expanded={showPasswordReset}
                  onClick={() => setShowPasswordReset((current) => !current)}
                  type="button"
                >
                  Забыли пароль?
                </button>
                {registrationEnabled ? (
                  <Link to={registerPath(continuation)}>Создать аккаунт</Link>
                ) : null}
              </div>
              {showPasswordReset ? (
                <form className="koordinata-login__recovery space-y-3" onSubmit={handlePasswordResetSubmit}>
                  <label className="block space-y-2">
                    <span className="text-sm font-medium text-slate-800">Логин для восстановления</span>
                    <Input
                      autoComplete="username"
                      name="password_reset_login"
                      onChange={(event) => setPasswordResetLogin(event.target.value)}
                      value={passwordResetLogin}
                    />
                  </label>
                  {passwordResetError ? (
                    <p aria-live="polite" className="rounded-[1rem] bg-rose-50 px-4 py-3 text-sm text-rose-700">
                      {passwordResetError}
                    </p>
                  ) : null}
                  {passwordResetMessage ? (
                    <p aria-live="polite" className="rounded-[1rem] bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
                      {passwordResetMessage}
                    </p>
                  ) : null}
                  <Button disabled={isPasswordResetSubmitting} size="sm" type="submit" variant="outline">
                    {isPasswordResetSubmitting ? "Отправляем..." : capabilities?.mail_recovery_enabled ? "Отправить ссылку на почту" : "Отправить заявку"}
                  </Button>
                  {capabilities?.mail_recovery_enabled ? (
                    <Button disabled={isPasswordResetSubmitting} size="sm" type="submit" value="manual" variant="outline">
                      Восстановить через администратора
                    </Button>
                  ) : null}
                </form>
              ) : null}
              {registrationEnabled !== true ? <p role="status" className="text-center">
                {registrationEnabled === null
                  ? "Проверяем доступность регистрации…"
                  : "Самостоятельная регистрация недоступна. Обратитесь к администратору."}
              </p> : null}
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
