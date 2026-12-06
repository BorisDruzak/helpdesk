import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SessionProvider, useSession } from "../../features/auth/session-provider";
import { RequesterHomePage } from "./home-page";

function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      "Content-Type": "application/json",
    },
  });
}

it.each([
  { connected: true, status: "VK Teams подключён", action: "Настройки VK Teams" },
  { connected: false, status: "VK Teams не подключён", action: "Подключить VK Teams" },
])("displays the VK Teams status $status with the profile and computer statuses", async ({ connected, status, action }) => {
  installDashboardMock({ vkTeamsEnabled: true, vkTeamsConnected: connected });
  renderHomePage();
  const readiness = within(await screen.findByRole("region", { name: "Профиль и компьютер" }));
  expect(await readiness.findByText(status)).toBeVisible();
  expect(readiness.getByRole("link", { name: action })).toHaveAttribute("href", "/app/requester/profile");
});

function renderHomePage() {
  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <SessionProvider>
        <MemoryRouter>{children}</MemoryRouter>
      </SessionProvider>
    );
  }

  function AuthenticatedHome() {
    const { session } = useSession();
    return session ? <RequesterHomePage /> : null;
  }

  return render(<AuthenticatedHome />, { wrapper: Wrapper });
}

function installDashboardMock({
  devices = [{ device_id: "device-1", hostname: "WORKSTATION-1", os: "Windows", agent_version: "3.1.71", online: true }],
  primaryDevice = devices[0] ?? null,
  primaryDeviceResolution = primaryDevice ? "available" : "missing",
  profileComplete = true,
  pendingConsents = 1,
  ticketsEmpty = false,
  pendingClaims = [],
  bootstrapStatus = 200,
  nextActions,
  vkTeamsEnabled = false,
  vkTeamsConnected = false,
}: {
  devices?: Array<Record<string, unknown>>;
  nextActions?: Array<{ key: string; label: string; href: string }>;
  primaryDevice?: Record<string, unknown> | null;
  primaryDeviceResolution?: "available" | "missing" | "ambiguous";
  profileComplete?: boolean;
  pendingConsents?: number;
  ticketsEmpty?: boolean;
  pendingClaims?: Array<Record<string, unknown>>;
  bootstrapStatus?: number;
  vkTeamsEnabled?: boolean;
  vkTeamsConnected?: boolean;
} = {}) {
  const rawTicketId = "550e8400-e29b-41d4-a716-446655440000";
  let pendingConsentCount = pendingConsents;
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url === "/api/web/session/me") {
      return jsonResponse({
        status: "success",
        data: {
          user_login: "requester",
          actor_role: "user",
          auth_type: "ui_token",
          vk_teams_enabled: vkTeamsEnabled,
          default_workspace: "requester",
          available_workspaces: ["requester"],
        },
      });
    }
    if (vkTeamsEnabled && url === "/api/web/session/vk-teams/link") {
      return jsonResponse({ status: "success", data: { enabled: true, connected: vkTeamsConnected } });
    }
    if (url === "/api/web/requester/bootstrap") {
      return jsonResponse({
        status: "success",
        data: {
          workspace: "requester",
          profile: profileComplete ? { person_id: "person-1", display_name: "Алексей Иванов" } : null,
          profile_completion: {
            complete: profileComplete,
            status: profileComplete ? "complete" : "required",
            setup_path: "/app/requester/profile/setup",
            required_fields: profileComplete ? [] : [{ key: "full_name", label: "ФИО" }],
            missing_fields: profileComplete ? [] : [{ key: "full_name", label: "ФИО" }],
            blocks: {
              ticket_create: !profileComplete,
              ticket_preview: !profileComplete,
              device_binding_confirmation: false,
            },
          },
          profile_schema: { schema_key: "requester_profile", fields: [], custom_fields: [], required_fields: [] },
          requester_context: {
            profile: { display_name: "Алексей Иванов", department: "ИТ", location: "Екатеринбург" },
          },
          devices,
          primary_device: primaryDevice,
          primary_device_resolution: {
            status: primaryDeviceResolution,
            reason_code: primaryDeviceResolution,
            candidate_count: primaryDeviceResolution === "ambiguous" ? devices.length : primaryDevice ? 1 : 0,
          },
          active_bindings: [],
          pending_registration_claims: pendingClaims,
          open_ticket_count: 1,
          tickets_requiring_user_action_count: pendingConsentCount ? 1 : 0,
          pending_consent_count: pendingConsentCount,
          next_actions: nextActions,
          recent_tickets: [],
          feature_flags: { requester_ticket_create: profileComplete, requester_no_device_create: false },
        },
      }, bootstrapStatus);
    }
    if (url === "/api/web/requester/tickets") {
      return jsonResponse({
        status: "success",
        data: {
          tickets: ticketsEmpty ? [] : [
            {
              ticket_id: rawTicketId,
              ticket_code: "T-000042",
              title: "VPN",
              description: "Не подключается VPN.",
              status: "waiting_user",
              requester_status_label: "Ждет пользователя",
              created_at: "2026-06-19T08:00:00Z",
            },
          ],
        },
      });
    }
    if (url === "/api/web/requester/consents?status=pending") {
      return jsonResponse({
        status: "success",
        data: {
          consents: Array.from({ length: pendingConsentCount }, (_, index) => ({
            consent_id: `consent-${index}`,
            subject_type: "remote_assist",
            subject_id: `subject-${index}`,
            ticket_id: rawTicketId,
            title: "Просмотр экрана",
            status: "pending",
            requested_by_actor_id: "support-operator-1",
            requested_by_role: "support",
            risk_level: "remote_view",
            reason: "Проверить ошибку на экране.",
            requested_action_payload_redacted: {
              session_id: "remote-session-secret",
              mode: "view_only",
              duration_minutes: 5,
            },
          })),
        },
      });
    }
    if (url === "/api/web/requester/consents/consent-0/approve") {
      pendingConsentCount = 0;
      return jsonResponse({ status: "success", data: { consent: { consent_id: "consent-0", status: "approved" } } });
    }
    if (url === "/api/web/requester/consents/consent-0/deny") {
      pendingConsentCount = 0;
      return jsonResponse({ status: "success", data: { consent: { consent_id: "consent-0", status: "denied" } } });
    }
    throw new Error(`Unexpected dashboard fetch: ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock as typeof fetch);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("RequesterHomePage", () => {
  it("renders a task-focused dashboard without loading forms, chat or device-link flows", async () => {
    const fetchMock = installDashboardMock();

    renderHomePage();

    expect(await screen.findByRole("heading", { name: "Чем можем помочь?" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Создать обращение" })).toHaveAttribute("href", "/app/requester/new");
    expect(screen.getByRole("link", { name: "Открыть список" })).toHaveAttribute("href", "/app/requester/tickets");
    expect(screen.getByRole("heading", { name: "Ожидают вашего решения" })).toBeInTheDocument();
    expect(screen.getAllByText("Просмотр экрана").length).toBeGreaterThan(0);
    expect(screen.queryByText("consent-0")).not.toBeInTheDocument();
    expect(screen.queryByText("remote-session-secret")).not.toBeInTheDocument();
    expect(screen.queryByText("550e8400-e29b-41d4-a716-446655440000")).not.toBeInTheDocument();
    expect(screen.getByText(/WORKSTATION-1/)).toBeInTheDocument();
    expect(screen.getByText("Профиль заполнен")).toBeInTheDocument();
    expect(screen.queryByLabelText("Краткие показатели")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Готовность кабинета" })).not.toBeInTheDocument();
    expect(screen.queryByText("Новое обращение")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Форма обращения заявителя")).not.toBeInTheDocument();
    expect(screen.queryByText("Код привязки")).not.toBeInTheDocument();
    expect(screen.queryByText("Публичный доступ")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Мой профиль" })).not.toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith("/api/web/requester/bootstrap", expect.anything());
      expect(fetchMock).toHaveBeenCalledWith("/api/web/requester/tickets", expect.anything());
      expect(fetchMock).toHaveBeenCalledWith("/api/web/requester/consents?status=pending", expect.anything());
    });
    const requestedUrls = fetchMock.mock.calls.map(([input]) => String(input));
    expect(requestedUrls).not.toContain("/public_api/ticket_forms/current?pack_key=request_forms");
    expect(requestedUrls).not.toContain("/api/service-catalog/current");
    expect(requestedUrls).not.toContain("/api/web/requester/profile");
    expect(requestedUrls).not.toContain("/api/web/session/vk-teams/link");

    fireEvent.click(screen.getByRole("button", { name: "Разрешить запрос согласия" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/web/requester/consents/consent-0/approve",
        expect.objectContaining({ method: "POST" }),
      );
    });
    expect(await screen.findByText("Согласие подтверждено")).toBeInTheDocument();
  });

  it("promotes profile setup before request creation when the requester is not ready", async () => {
    installDashboardMock({ devices: [], profileComplete: false, pendingConsents: 0 });

    renderHomePage();

    expect(await screen.findByRole("heading", { name: "Чем можем помочь?" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Заполнить профиль" })).toHaveAttribute("href", "/app/requester/profile/setup");
    expect(screen.getAllByText("Профиль нужно заполнить").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Устройство не привязано").length).toBeGreaterThan(0);
    expect(screen.queryByText("Сохранить профиль")).not.toBeInTheDocument();
  });

  it("hides the header create action when server next action is already create request", async () => {
    installDashboardMock({
      pendingConsents: 0,
      nextActions: [{ key: "continue_requests", label: "Создать обращение", href: "/app/requester/new" }],
    });

    renderHomePage();

    expect(await screen.findByRole("heading", { name: "Чем можем помочь?" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Создать обращение" })).toHaveLength(1);
  });

  it("does not display the first device as primary when server resolution is ambiguous", async () => {
    installDashboardMock({
      devices: [
        { device_id: "device-1", hostname: "WORKSTATION-1", os: "Windows", online: true },
        { device_id: "device-2", hostname: "WORKSTATION-2", os: "Linux", online: false },
      ],
      primaryDevice: null,
      primaryDeviceResolution: "ambiguous",
      pendingConsents: 0,
    });

    renderHomePage();

    expect(await screen.findByRole("heading", { name: "Чем можем помочь?" })).toBeInTheDocument();
    expect(screen.getByText("Основной компьютер не выбран")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Мои устройства" })).toHaveAttribute("href", "/app/requester/devices");
    expect(screen.queryByText("WORKSTATION-1")).not.toBeInTheDocument();
    expect(screen.queryByText("WORKSTATION-2")).not.toBeInTheDocument();
  });

  it("keeps one create action and a useful empty state without requiring a computer", async () => {
    installDashboardMock({ devices: [], ticketsEmpty: true, pendingConsents: 0 });
    renderHomePage();
    expect(await screen.findByText("Обращений пока нет")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Создать обращение" })).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Привязать компьютер" })).toHaveAttribute("href", "/app/requester/devices/link");
  });

  it("distinguishes a linked offline computer from a missing binding", async () => {
    installDashboardMock({ devices: [{ device_id: "d1", hostname: "LINUX-1", online: false }], pendingConsents: 0 });
    renderHomePage();
    expect(await screen.findByText(/LINUX-1/)).toBeInTheDocument();
    expect(screen.getByText(/Не в сети/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Привязать компьютер" })).not.toBeInTheDocument();
  });

  it("shows pending ownership review instead of requesting another code", async () => {
    installDashboardMock({ devices: [], pendingConsents: 0, pendingClaims: [{ claim_id: "claim-1" }] });
    renderHomePage();
    expect(await screen.findByText("Привязка на проверке")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Привязать компьютер" })).not.toBeInTheDocument();
  });

  it("does not report readiness before loading or when bootstrap fails", async () => {
    installDashboardMock({ bootstrapStatus: 503 });
    renderHomePage();
    expect(await screen.findByText("Загружаем главную страницу кабинета")).toBeInTheDocument();
    expect(screen.queryByText("Профиль заполнен")).not.toBeInTheDocument();
    expect(await screen.findByText("Не удалось открыть кабинет", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.queryByText("Профиль заполнен")).not.toBeInTheDocument();
  });
});
