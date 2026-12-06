import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LoginPage } from "./login-page";
import { WebSessionApiError } from "./api";

const { login } = vi.hoisted(() => ({ login: vi.fn() }));

vi.mock("./session-provider", () => ({
  useSession: () => ({ status: "anonymous", session: null, login }),
}));

afterEach(() => {
  vi.unstubAllGlobals();
  login.mockReset();
});

it("submits ticket email consent only after the requester checks the box", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({
    status: "success", data: { self_registration_enabled: false, ticket_email_login_consent_required: true },
  })));
  login.mockRejectedValueOnce(new WebSessionApiError("Отметьте получение уведомлений.", 400, "TICKET_EMAIL_CONSENT_REQUIRED"));
  login.mockResolvedValueOnce(null);
  render(<MemoryRouter><LoginPage /></MemoryRouter>);

  const consent = await screen.findByRole("checkbox", { name: "Принимаю служебные уведомления по своим заявкам" });
  expect(consent).not.toBeChecked();
  fireEvent.change(screen.getByLabelText("Логин"), { target: { value: "requester" } });
  fireEvent.change(screen.getByLabelText("Пароль"), { target: { value: "sample-password" } });
  fireEvent.click(screen.getByRole("button", { name: "Войти" }));
  expect(await screen.findByText("Отметьте получение уведомлений.")).toBeVisible();
  expect(login).toHaveBeenNthCalledWith(1, { login: "requester", password: "sample-password" });
  fireEvent.click(consent);
  fireEvent.click(screen.getByRole("button", { name: "Войти" }));
  expect(login).toHaveBeenNthCalledWith(2, { login: "requester", password: "sample-password", ticket_email_consent: true });
});

it("brands the login form and lets users verify their password without submitting", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => { throw new Error("offline"); }));
  render(<MemoryRouter><LoginPage /></MemoryRouter>);

  expect(screen.getByText("КООРДИНАТА")).toBeVisible();
  expect(screen.getByRole("heading", { level: 1, name: "Вход в систему" })).toBeVisible();
  const password = screen.getByLabelText("Пароль", { exact: true });
  fireEvent.change(password, { target: { value: "sample-password" } });
  fireEvent.click(screen.getByRole("button", { name: "Показать пароль" }));
  expect(password).toHaveAttribute("type", "text");
  expect(password).toHaveValue("sample-password");
  fireEvent.click(screen.getByRole("button", { name: "Скрыть пароль" }));
  expect(password).toHaveAttribute("type", "password");
  await screen.findByText("Самостоятельная регистрация недоступна. Обратитесь к администратору.");
});

describe("domain login entry", () => {
  it.each([
    ["identity_unlinked", "Доменная учётная запись пока не связана с профилем в системе «КООРДИНАТА». Обратитесь к администратору для проверки связи с вашим существующим профилем."],
    ["identity_unavailable", "Вход с этой доменной учётной записью недоступен. Обратитесь к администратору."],
    ["oidc_unavailable", "Сервис доменного входа временно недоступен. Повторите попытку позже или войдите по логину и паролю."],
    ["oidc_authentication_failed", "Не удалось завершить доменный вход. Повторите попытку или войдите по логину и паролю."],
    ["rate_limited", "Слишком много попыток доменного входа. Подождите минуту и повторите попытку."],
    ["oidc_disabled", "Доменный вход сейчас недоступен. Используйте логин и пароль."],
  ])("shows safe Russian recovery for %s", async (code, message) => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ status: "success", data: {
      self_registration_enabled: false, sso_enabled: true,
    } }), { headers: { "content-type": "application/json" } })));
    render(<MemoryRouter initialEntries={[`/app/login?sso_error=${code}&error_description=private-provider-message&next=https://evil.test`]}><LoginPage /></MemoryRouter>);
    expect(screen.getByRole("alert")).toHaveTextContent(message);
    expect(screen.queryByText(/private-provider-message/)).not.toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Войти через AD" })).toHaveAttribute("href", "/api/web/session/oidc/login");
    expect(screen.getByRole("button", { name: "Войти" })).toBeVisible();
  });

  it.each(["https://evil.test", "__proto__", "private-provider-message"])("ignores unrecognized SSO message %s", (code) => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new Error("offline"); }));
    render(<MemoryRouter initialEntries={[`/app/login?sso_error=${encodeURIComponent(code)}`]}><LoginPage /></MemoryRouter>);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("offers fixed server SSO navigation while retaining password login", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ status: "success", data: {
      self_registration_enabled: false, sso_enabled: true,
    } }), { headers: { "content-type": "application/json" } })));
    render(<MemoryRouter initialEntries={["/app/login?next=https://untrusted.test"]}><LoginPage /></MemoryRouter>);
    expect(screen.queryByRole("link", { name: "Войти через AD" })).not.toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Войти через AD" })).toHaveAttribute("href", "/api/web/session/oidc/login");
    expect(screen.getByLabelText("Логин")).toBeVisible();
    expect(screen.getByLabelText("Пароль")).toBeVisible();
    expect(screen.getByRole("button", { name: "Войти" })).toBeVisible();
  });

  it("uses the shared login capabilities to show VK Teams alongside AD", async () => {
    const fetch = vi.fn(async () => new Response(JSON.stringify({ status: "success", data: {
      self_registration_enabled: false, sso_enabled: true, vk_teams_enabled: true,
    } }), { headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", fetch);
    render(<MemoryRouter><LoginPage /></MemoryRouter>);
    expect(await screen.findByRole("button", { name: "Войти через VK Teams" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Войти через AD" })).toBeVisible();
    expect(fetch).toHaveBeenCalledExactlyOnceWith("/api/web/session/capabilities", expect.anything());
  });

  it.each(["disabled", "unavailable", "legacy"])("hides SSO when policy is %s", async (state) => {
    vi.stubGlobal("fetch", vi.fn(async () => {
      if (state === "unavailable") throw new Error("unavailable");
      return new Response(JSON.stringify({ status: "success", data: {
        self_registration_enabled: false, ...(state === "legacy" ? {} : { sso_enabled: false }),
      } }), { headers: { "content-type": "application/json" } });
    }));
    render(<MemoryRouter><LoginPage /></MemoryRouter>);
    await waitFor(() => expect(screen.queryByText("Проверяем доступность регистрации…")).not.toBeInTheDocument());
    expect(screen.queryByRole("link", { name: "Войти через AD" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Войти через VK Teams" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Войти" })).toBeVisible();
  });
});

it("offers email recovery alongside the existing administrator request", async () => {
  const request = vi.fn(async (url: string) => {
    if (url.endsWith("/capabilities")) return Response.json({
      status: "success",
      data: { self_registration_enabled: false, mail_recovery_enabled: true },
    });
    return Response.json({ status: "success", data: { accepted: true } });
  });
  vi.stubGlobal("fetch", request);
  render(<MemoryRouter initialEntries={["/app/login?forgot_password=1"]}><LoginPage /></MemoryRouter>);

  const mail = await screen.findByRole("button", { name: "Отправить ссылку на почту" });
  fireEvent.change(screen.getByLabelText("Логин для восстановления"), { target: { value: "test-requester" } });
  fireEvent.click(mail);
  expect(await screen.findByText(/Если для этой учётной записи доступно восстановление/)).toBeVisible();
  expect(request).toHaveBeenCalledWith("/api/web/session/mail/recovery", expect.objectContaining({ method: "POST" }));

  fireEvent.click(screen.getByRole("button", { name: "Восстановить через администратора" }));
  expect(await screen.findByText("Заявка отправлена администратору.")).toBeVisible();
  expect(request).toHaveBeenCalledWith("/api/web/session/password-reset-requests", expect.objectContaining({ method: "POST" }));
});
