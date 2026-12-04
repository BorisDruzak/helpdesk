import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { RouterProvider, createMemoryRouter, type RouteObject } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SessionProvider } from "../features/auth/session-provider";
import { appRoutes } from "./router";

// Route selection is tested here; the real compact workspace has component coverage.
vi.mock("../pages/tickets/list-page", () => ({
  TicketListPage: () => <section data-testid="compact-queue-route"><h2>Очередь обращений</h2></section>,
}));

function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      "Content-Type": "application/json"
    }
  });
}

function renderApp(initialEntries: string[], fetchMock: typeof fetch) {
  vi.stubGlobal("fetch", fetchMock);

  const router = createMemoryRouter(appRoutes, {
    initialEntries
  });

  render(
    <SessionProvider>
      <RouterProvider router={router} />
    </SessionProvider>
  );

  return { router };
}

function collectRoutePaths(routes: RouteObject[]): string[] {
  const paths: string[] = [];
  const visit = (route: RouteObject) => {
    if (route.path) {
      paths.push(route.path);
    }
    route.children?.forEach(visit);
  };
  routes.forEach(visit);
  return paths;
}

function createSupportSession() {
  return {
    user_login: "support1",
    actor_role: "support",
    auth_type: "ui_token",
    default_workspace: "support",
    available_workspaces: ["support"],
    permissions: [
      "workspace.support.view",
      "ticket.queue.view",
      "ticket.detail.view",
      "ticket.comment.public",
      "ticket.comment.internal",
      "ticket.status.change",
      "ticket.playbook.run",
      "ticket.tool.run",
      "module.tool.run.low_risk",
      "module.tool.run.high_risk",
      "ticket.passport.manage",
      "settings.view",
    ]
  };
}

function createSupportAdminWorkspaceOnlySession() {
  return {
    ...createSupportSession(),
    default_workspace: "admin",
    available_workspaces: ["admin", "support"],
    permissions: [
      ...createSupportSession().permissions,
      "workspace.admin.view",
    ]
  };
}

function createAdminSession() {
  return {
    user_login: "admin1",
    actor_role: "admin",
    auth_type: "ui_token",
    default_workspace: "admin",
    available_workspaces: ["admin", "support"],
    permissions: [
      "workspace.admin.view",
      "workspace.support.view",
      "ticket.queue.view",
      "ticket.detail.view",
      "ticket.comment.public",
      "ticket.comment.internal",
      "ticket.status.change",
      "ticket.playbook.run",
      "ticket.tool.run",
      "module.tool.run.low_risk",
      "module.tool.run.high_risk",
      "ticket.passport.manage",
      "admin.inventory.view",
      "admin.registry.view",
      "admin.modules.view",
      "admin.forms.view",
      "admin.playbooks.view",
      "admin.observer.view",
      "admin.access.view",
      "settings.view",
    ]
  };
}

function createRequesterSession() {
  return {
    user_login: "requester@example.test",
    actor_role: "user",
    auth_type: "web_session",
    default_workspace: "requester",
    available_workspaces: ["requester"],
    permissions: ["workspace.requester.view"],
    permissions_version: "phase-c",
  };
}

function createRequesterFetchMock() {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);

    if (url.endsWith("/api/web/session/me")) {
      return jsonResponse({ status: "success", data: createRequesterSession() });
    }

    if (url.endsWith("/api/web/notifications/unread_count")) {
      return jsonResponse({ status: "ok", unread_count: 0 });
    }

    if (url.endsWith("/api/web/requester/bootstrap")) {
      return jsonResponse({
        status: "success",
        data: {
          workspace: "requester",
          profile: {
            person_id: "person-1",
            display_name: "Иван Петров",
            full_name: "Иван Петров",
            email: "requester@example.test",
            phone: "+7 343 000-00-01",
            department_id: "dept-it",
            location_id: "loc-ekb",
            status: "active",
          },
          profile_completion: {
            complete: true,
            required: true,
            status: "complete",
            required_fields: [],
            missing_fields: [],
            setup_path: "/app/requester/profile/setup",
            blocks: {
              ticket_create: false,
              ticket_preview: false,
              knowledge_requester_actions: false,
              device_binding_confirmation: false,
            },
          },
          profile_schema: { fields: [], custom_fields: [], required_fields: [] },
          requester_context: {
            profile: { full_name: "Иван Петров", department: "ИТ", location: "Екатеринбург" },
            device: null,
            form_prefill: {},
            routing_facts: {},
            summary: [],
          },
          devices: [],
          active_bindings: [],
          pending_registration_claims: [],
          open_ticket_count: 0,
          tickets_requiring_user_action_count: 0,
          pending_consent_count: 0,
          recent_tickets: [],
          feature_flags: {
            requester_ticket_create: true,
            requester_owned_device_create: true,
            requester_no_device_create: true,
          },
          policies: { device_selection_required: false },
        },
      });
    }

    if (url.endsWith("/api/web/requester/tickets") && init?.method !== "POST") {
      return jsonResponse({ status: "success", data: { tickets: [] } });
    }

    if (url.endsWith("/api/web/requester/consents?status=pending")) {
      return jsonResponse({ status: "success", data: { consents: [] } });
    }

    if (url === "/public_api/ticket_forms/current?pack_key=request_forms") {
      return jsonResponse({
        status: "ok",
        pack: {
          key: "request_forms",
          version: "phase-c",
          forms: [
            {
              key: "workplace_issue",
              title: "Проблема с рабочим местом",
              fields: [],
              availability_policy: { available_without_agent_binding: true },
            },
          ],
        },
      });
    }

    if (url.endsWith("/api/service-catalog/current")) {
      return jsonResponse({ status: "ok", catalog_version: "phase-c", services: [], offerings: [], categories: [] });
    }

    throw new Error(`Unexpected fetch: ${url}`);
  });
}

function createCommandCenterPayload() {
  return {
    generated_at: "2026-05-19T10:00:00+00:00",
    scope: "team",
    filters: {
      queue: null,
      assignee: null,
      query: null,
      window_hours: 24,
      limit_per_section: 8
    },
    summary: {
      total_attention_items: 0,
      critical_count: 0,
      warning_count: 0,
      info_count: 0,
      new_unassigned_count: 0,
      operator_action_count: 0,
      unread_user_messages_count: 0,
      sla_risk_count: 0,
      ola_risk_count: 0,
      pending_approval_count: 0,
      pending_consent_count: 0,
      failed_operation_count: 0,
      agent_offline_active_count: 0,
      diagnostics_recommended_count: 0,
      closure_blocked_count: 0,
      similar_spikes_count: 0
    },
    sections: [],
    metadata: {}
  };
}

function createWorkspaceSummaryPayload() {
  return {
    views: {},
    queues: [],
    smart_view_counts: [],
    smart_view_options: []
  };
}

function createTechOverviewPayload() {
  return {
    status: "ok",
    overview: {
      postgres_health: { status: "ok", label: "PostgreSQL" },
      agent_health: { total: 3, online: 2, stale: 1, offline: 0 },
      operations_health: { stuck_count: 1, failed_recent_count: 2 },
      update_health: { pending_updates: 1, failed_updates: 0 },
      service_health: { http: "running", control_plane: "running" },
      generated_at: "2026-05-21T10:00:00+00:00",
    },
  };
}

function createTechAlertsPayload() {
  return {
    status: "ok",
    alerts: [
      {
        severity: "warning",
        title: "Операции требуют внимания",
        description: "Есть зависшая операция.",
        created_at: "2026-05-21T10:01:00+00:00",
      },
    ],
  };
}

function createTechLogsPayload() {
  return {
    status: "ok",
    logs: [
      {
        ts: "2026-05-21T10:02:00+00:00",
        level: "ERROR",
        logger: "server.housekeeping",
        message: "Inventory refresh runtime already running",
      },
    ],
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("appRoutes", () => {
  it("registers the Users workspace and redirects the legacy Access route", () => {
    expect(collectRoutePaths(appRoutes)).toContain("admin/users");
    const findRoute = (routes: RouteObject[]): RouteObject | undefined => {
      for (const route of routes) {
        if (route.path === "admin/access") return route;
        const found = findRoute(route.children ?? []);
        if (found) return found;
      }
    };
    const access = findRoute(appRoutes)?.element as React.ReactElement<{ children: React.ReactElement<{ to: string; replace: boolean }> }>;
    expect(access.props.children.props.to).toBe("/app/admin/users?tab=access");
    expect(access.props.children.props.replace).toBe(true);
  });
  it.each(["/app/admin/request-template-studio", "/app/admin/registry", "/app/tickets", "/app"])(
    "opens only the read-only Studio for an auditor without workspace grants (%s)", async initialPath => {
      const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        expect(init?.method ?? "GET").toBe("GET");
        if (url.endsWith("/api/web/session/me")) return jsonResponse({ status: "success", data: {
          user_login: "auditor@example.test", actor_role: "auditor", auth_type: "web_session",
          default_workspace: null, available_workspaces: [], permissions: [],
        } });
        if (url.includes("/api/web/admin/request-studio/catalog")) return jsonResponse({ status: "success", data: {
          services: [], offerings: [], categories: [], scenarios: [], legacy_offerings: [], total: 0,
        } });
        if (url.endsWith("/api/web/notifications/unread_count")) return jsonResponse({ status: "ok", unread_count: 0 });
        throw new Error(`Unexpected fetch: ${url}`);
      });
      const { router } = renderApp([initialPath], fetchMock as typeof fetch);
      // The lazy Studio module may transform slowly while other test workers run.
      expect(await screen.findByRole("region", { name: "Каталог услуг" }, { timeout: 5000 })).toBeInTheDocument();
      expect(router.state.location.pathname).toBe("/app/admin/request-template-studio");
      expect(screen.queryByRole("button", { name: "Создать услугу" })).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Создать категорию" })).not.toBeInTheDocument();
      expect(screen.queryByRole("link", { name: "Реестр" })).not.toBeInTheDocument();
    },
  );

  it("opens the shared ticket screen for managers and preserves a legacy selected ticket", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/web/session/me")) return jsonResponse({ status: "success", data: {
        ...createAdminSession(), actor_role: "manager", default_workspace: "support", available_workspaces: ["support"],
        permissions: ["workspace.support.view", "ticket.queue.view", "ticket.detail.view", "reports.view", "service.catalog.author",
          "settings.view", "settings.manage_queues", "settings.manage_routing"],
      } });
      if (url.endsWith("/api/web/notifications/unread_count")) return jsonResponse({ status: "ok", unread_count: 0 });
      throw new Error(`Unexpected fetch: ${url}`);
    });
    const { router } = renderApp(["/app/management?ticket=ticket-1"], fetchMock as typeof fetch);
    expect(await screen.findByTestId("compact-queue-route", {}, { timeout: 5000 })).toBeVisible();
    expect(router.state.location.pathname).toBe("/app/tickets/ticket-1");
    const nav = screen.getByRole("navigation", { name: "Навигация поддержки" });
    expect(within(nav).getByRole("link", { name: "Услуги" })).toHaveAttribute("href", "/app/admin/request-template-studio");
    expect(within(nav).getByRole("link", { name: "Настройки службы" })).toHaveAttribute("href", "/app/admin/settings");
    expect(within(nav).queryByRole("link", { name: "Согласования" })).not.toBeInTheDocument();
  });

  it("opens the shared Studio in the support shell without global Studio management", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/web/session/me")) return jsonResponse({ status: "success", data: {
        ...createAdminSession(), actor_role: "manager", default_workspace: "support", available_workspaces: ["support"],
        permissions: ["workspace.support.view", "service.catalog.author", "ticket.queue.view", "ticket.detail.view"],
      } });
      if (url.includes("/api/web/admin/request-studio/catalog")) return jsonResponse({ status: "success", data: {
        services: [], offerings: [], categories: [], scenarios: [], legacy_offerings: [], total: 0,
      } });
      if (url.endsWith("/api/web/notifications/unread_count")) return jsonResponse({ status: "ok", unread_count: 0 });
      throw new Error(`Unexpected fetch: ${url}`);
    });
    const { router } = renderApp(["/app/management/services"], fetchMock as typeof fetch);
    expect(await screen.findByRole("region", { name: "Каталог услуг" }, { timeout: 5000 })).toBeVisible();
    expect(router.state.location.pathname).toBe("/app/admin/request-template-studio");
    expect(screen.getByRole("navigation", { name: "Навигация поддержки" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Создать услугу" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Создать категорию" })).not.toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Разделы администрирования" })).not.toBeInTheDocument();
  });

  it("keeps requester routes explicit without the legacy section wildcard", () => {
    const paths = collectRoutePaths(appRoutes);

    expect(paths).toContain("requester");
    expect(paths).toContain("requester/new");
    expect(paths).toContain("requester/tickets");
    expect(paths).toContain("requester/profile");
    expect(paths).toContain("requester/devices");
    expect(paths).toContain("requester/create");
    expect(paths).not.toContain("requester/:section");
  });

  it("does not register local Knowledge pages", () => {
    const paths = collectRoutePaths(appRoutes);

    expect(paths).not.toContain("kb");
    expect(paths).not.toContain("kb/articles/:slug");
    expect(paths).not.toContain("kb/spaces/:spaceCode");
    expect(paths).not.toContain("kb/tags/:tag");
    expect(paths).not.toContain("kb/search");
    expect(paths).not.toContain("kb/ask");
    expect(paths).not.toContain("knowledge");
    expect(paths).not.toContain("knowledge/articles/:itemId");
    expect(paths.some((path) => path === "admin/knowledge" || path.startsWith("admin/knowledge/"))).toBe(false);
  });

  it("redirects anonymous users to the redesigned login page", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);

      if (url.endsWith("/api/web/session/me")) {
        return new Response("", { status: 401 });
      }

      throw new Error(`Unexpected fetch: ${url}`);
    });

    renderApp(["/app/tickets"], fetchMock as typeof fetch);

    expect(await screen.findByRole("heading", { name: "Вход в систему" })).toBeInTheDocument();
    expect(screen.getByLabelText("Логин")).toBeInTheDocument();
    expect(screen.getByLabelText("Пароль")).toBeInTheDocument();
    expect(screen.queryByText(/admin \/ admin123/)).not.toBeInTheDocument();
    expect(screen.queryByText(/op1 \/ 1\.Abcdef/)).not.toBeInTheDocument();
  });

  it("opens the compact queue for support role and keeps advanced operations in the menu", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);

      if (url.endsWith("/api/web/session/me")) {
        return jsonResponse({
          status: "success",
          data: createSupportSession()
        });
      }

      if (url.startsWith("/api/web/support/command-center")) {
        return jsonResponse({
          status: "success",
          data: createCommandCenterPayload()
        });
      }

      if (url.startsWith("/api/web/support/workspace/summary")) {
        return jsonResponse({
          status: "success",
          data: createWorkspaceSummaryPayload()
        });
      }

      throw new Error(`Unexpected fetch: ${url}`);
    });

    renderApp(["/app"], fetchMock as typeof fetch);

    expect(await screen.findByTestId("compact-queue-route")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Расширенный центр/ })).not.toBeInTheDocument();
    expect((await screen.findAllByRole("link", { name: /Очередь обращений/ })).length).toBeGreaterThan(0);
    expect(screen.queryByRole("link", { name: "Тикеты" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Устройства/ })).not.toBeInTheDocument();
  });

  it("keeps the operator command center reachable as advanced operations", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);

      if (url.endsWith("/api/web/session/me")) {
        return jsonResponse({
          status: "success",
          data: createSupportSession()
        });
      }

      if (url.startsWith("/api/web/support/command-center")) {
        return jsonResponse({
          status: "success",
          data: createCommandCenterPayload()
        });
      }

      if (url.startsWith("/api/web/support/workspace/summary")) {
        return jsonResponse({
          status: "success",
          data: createWorkspaceSummaryPayload()
        });
      }

      throw new Error(`Unexpected fetch: ${url}`);
    });

    const { router } = renderApp(["/app/support/advanced"], fetchMock as typeof fetch);

    expect(await screen.findByTestId("compact-queue-route")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/app/tickets");
    expect(router.state.location.search).toBe("?view=actions");
  });

  it("returns support user from /app/admin to tickets after login", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);

      if (url.endsWith("/api/web/session/me")) {
        return new Response("", { status: 401 });
      }

      if (url.endsWith("/api/web/session/login")) {
        expect(init?.method).toBe("POST");
        expect(init?.body).toBe(JSON.stringify({ login: "support", password: "secret" }));

        return jsonResponse({
          status: "success",
          data: createSupportSession()
        });
      }

      if (url.startsWith("/api/web/support/command-center")) {
        return jsonResponse({
          status: "success",
          data: createCommandCenterPayload()
        });
      }

      if (url.startsWith("/api/web/support/workspace/summary")) {
        return jsonResponse({
          status: "success",
          data: createWorkspaceSummaryPayload()
        });
      }

      throw new Error(`Unexpected fetch: ${url}`);
    });

    renderApp(["/app/admin"], fetchMock as typeof fetch);

    fireEvent.change(await screen.findByLabelText("Логин"), {
      target: { value: "support" }
    });
    fireEvent.change(screen.getByLabelText("Пароль"), {
      target: { value: "secret" }
    });
    fireEvent.click(screen.getByRole("button", { name: "Войти" }));

    expect(await screen.findByTestId("compact-queue-route")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Устройства/ })).not.toBeInTheDocument();
  });

  it("renders system status as the admin landing page", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);

      if (url.endsWith("/api/web/session/me")) {
        return jsonResponse({
          status: "success",
          data: createAdminSession()
        });
      }

      if (url.endsWith("/api/web/notifications/unread_count")) {
        return jsonResponse({ status: "ok", unread_count: 0 });
      }

      if (url.endsWith("/api/web/admin/tech/status")) {
        return jsonResponse({
          generated_at: "2026-12-03T08:00:00Z",
          resources: { cpu_count: 4, load: [0.5, 0.6, 0.7], memory: null, disk: null },
          services: { helpdesk: "ok", postgresql: "ok", observer: "unknown" },
        });
      }

      throw new Error(`Unexpected fetch: ${url}`);
    });

    renderApp(["/app/admin"], fetchMock as typeof fetch);

    expect(await screen.findByRole("heading", { name: "Состояние системы" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Устройства$/ })).not.toBeInTheDocument();
    const adminMobileNav = screen.getByRole("navigation", { name: "Разделы администрирования" });
    expect(within(adminMobileNav).getByRole("link", { name: "Состояние" })).toHaveAttribute("aria-current", "page");
    expect(within(adminMobileNav).getByRole("link", { name: "Техническая поддержка" })).toHaveAttribute("href", "/app/admin/users");
    expect(within(adminMobileNav).getByRole("link", { name: "Услуги" })).toHaveAttribute("href", "/app/admin/request-template-studio");
    expect(within(adminMobileNav).getByRole("link", { name: "Настройки" })).toHaveAttribute("href", "/app/admin/settings/status");
  });

  it("opens Capability Studio for admin users", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);

      if (url.endsWith("/api/web/session/me")) {
        return jsonResponse({
          status: "success",
          data: createAdminSession()
        });
      }

      if (url.startsWith("/api/web/admin/capabilities?")) {
        return jsonResponse({
          status: "ok",
          count: 2,
          capabilities: [
            {
              id: "server.dns.resolve",
              title: "DNS resolve",
              description: "Resolve DNS from server",
              provider_id: "server_builtin",
              provider_type: "server_builtin",
              execution_target: "server_builtin",
              tool_kind: "diagnostic",
              risk_level: "low",
              readiness: "available",
              reason: null,
              actions: ["run"],
              requires_consent: false,
              requires_integration: false,
              install_required_on_agent: false,
              evidence: {
                produces_evidence: true,
                kind: "network.dns",
                domain: "network",
                perspective: "server",
                passport_eligible: true
              },
              artifacts: { may_produce_artifacts: false, artifact_kinds: [] }
            },
            {
              id: "zabbix.problems.lookup",
              title: "Zabbix problems",
              provider_id: "zabbix",
              provider_type: "server_connector",
              execution_target: "server_connector",
              tool_kind: "diagnostic",
              risk_level: "low",
              readiness: "integration_not_configured",
              reason: "Integration is not configured",
              actions: ["configure_integration"],
              requires_consent: false,
              requires_integration: true,
              integration_key: "zabbix",
              install_required_on_agent: false,
              evidence: {
                produces_evidence: true,
                kind: "monitoring.problems",
                domain: "monitoring",
                perspective: "monitoring",
                passport_eligible: true
              },
              artifacts: { may_produce_artifacts: false, artifact_kinds: [] }
            }
          ]
        });
      }

      if (url.startsWith("/api/web/admin/capabilities/provider-configs?")) {
        return jsonResponse({ status: "ok", provider_configs: [], count: 0 });
      }

      throw new Error(`Unexpected fetch: ${url}`);
    });

    renderApp(["/app/admin/capabilities"], fetchMock as typeof fetch);

    expect(await screen.findByRole("heading", { name: "Capabilities" }, { timeout: 5000 })).toBeInTheDocument();
    expect((await screen.findAllByRole("link", { name: /Возможности/ })).length).toBeGreaterThan(0);
    expect(await screen.findByText("server.dns.resolve")).toBeInTheDocument();
    expect(await screen.findByText("zabbix.problems.lookup")).toBeInTheDocument();
  });

  it("opens the migrated tech panel for admin users", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);

      if (url.endsWith("/api/web/session/me")) {
        return jsonResponse({
          status: "success",
          data: createAdminSession()
        });
      }

      if (url.endsWith("/api/web/admin/tech/snapshot")) {
        return jsonResponse({
          generated_at: "2026-05-21T08:00:00Z",
          readiness: {
            status: "blocked",
            score: 40,
            blockers: [{ key: "postgres_reachable", title: "PostgreSQL недоступен", status: "blocked", severity: "critical", description: "PostgreSQL health check failed" }],
            warnings: [],
            gates: [{ key: "postgres_reachable", title: "PostgreSQL недоступен", status: "blocked", severity: "critical", description: "PostgreSQL health check failed" }],
          },
          security: {
            auth_mode: { db_users_enabled: true, config_fallback_enabled: false, in_memory_fallback_possible: false, status: "ok", notes: [] },
            session_cookie: { secure: false, httponly: true, samesite: "lax", status: "warning", notes: [] },
            token_channels: { query_token_allowed: true, status: "warning" },
            agent_connection_policy: { mode: "manual", status: "ok", pending_requests: 0, stale_pending_requests: 0 },
            audit: { failed_logins_recent: 0, locked_users_count: 0, invalid_agent_tokens_recent: 0 },
          },
          runtime: {
            services: [{ key: "api", title: "API", status: "ok" }],
            web_sockets: { ui_connections: 0, agent_connections: 0 },
            schedulers: { operation_watchdog: "running", ticket_sla_watchdog: "running", ticket_auto_close_watchdog: "running", inventory_scheduler: "unknown", observer_refresh_runtime: "unknown" },
          },
          database: { persistence_enabled: true, reachable: false, migrations_status: "unknown", last_backup: null, last_restore_drill: null },
          agents: { total: 0, online: 0, offline: 0, stale: 0, pending_connection_requests: 0, reprovision_required: 0, invalid_token_recent: 0, below_baseline: null, update_in_progress: 0, update_failed_recent: 0, update_timed_out_recent: 0, awaiting_handshake_confirm: 0, problem_devices: [] },
          operations: { queued_stuck: 0, sent_stuck: 0, running_stuck: 0, items: [] },
          logs: { problem_logs: [{ id: "log-1", level: "error", message: "Inventory refresh runtime already running", created_at: "2026-05-21T07:55:00Z" }] },
          alerts: [{ id: "alert-1", title: "Операции требуют внимания", severity: "critical" }],
          release: { gate: "unknown" },
          smoke: { status: "unknown", last_business_smoke: null, last_health_smoke: null },
          links: { observer: "/app/admin/observer", inventory: "/app/admin/inventory", device_operations: "/app/admin/device-operations", command_center: "/app/support", approval_center: "/app/support/approvals", logs: "/app/admin/tech?tab=logs" },
        });
      }

      throw new Error(`Unexpected fetch: ${url}`);
    });

    const { router } = renderApp(["/app/admin/tech#diagnostics"], fetchMock as typeof fetch);

    expect(await screen.findByRole("heading", { name: "Техпанель стенда" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/app/admin/settings/tech");
    expect(router.state.location.hash).toBe("#diagnostics");
    expect(await screen.findByText("BLOCKED")).toBeInTheDocument();
    expect(await screen.findByText("PostgreSQL недоступен")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Логи и сигналы/ })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith("/api/web/admin/tech/snapshot", { credentials: "same-origin" });
  });

  it("opens the AI integration MCP page for admin users", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);

      if (url.endsWith("/api/web/session/me")) {
        return jsonResponse({
          status: "success",
          data: createAdminSession()
        });
      }

      if (url.endsWith("/api/web/admin/ai-integration/mcp")) {
        return jsonResponse({
          status: "ok",
          generated_at: "2026-06-06T10:00:00Z",
          mcp: {
            manifest: {
              name: "helpdesk-server-debug",
              mode: "debug_readonly",
              tools: ["helpdesk_db_health", "observer_runtime_status"],
              safety: { no_business_mutation: true, no_run_tool: true },
            },
            db_health: { status: "ok", reachable: true, latency_ms: 2.1 },
            runtime_status: {
              status: "ok",
              runtime_snapshot_available: true,
              confidence: "fresh",
              snapshot: {
                git_revision: "abc1234",
                service_health: { agent_ws_connections: 0 },
                mcp: { mode: "debug_readonly" },
              },
            },
            reload: {
              required_after_deploy: true,
              codex_restart_recommended: true,
              status_text: "Перезапустите MCP/Codex после deploy",
            },
          },
        });
      }

      if (url.endsWith("/api/web/session/capabilities")) {
        return jsonResponse({ status: "success", data: { self_registration_enabled: false, mail_recovery_enabled: false } });
      }

      throw new Error(`Unexpected fetch: ${url}`);
    });

    const { router } = renderApp(["/app/admin/ai-integration"], fetchMock as typeof fetch);

    expect(await screen.findByRole("heading", { name: "Интеграция ИИ" })).toBeInTheDocument();
    expect(await screen.findByText("helpdesk-server-debug")).toBeInTheDocument();
    expect(await screen.findByText("debug_readonly")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith("/api/web/admin/ai-integration/mcp", { credentials: "same-origin" });
    expect(router.state.location.pathname).toBe("/app/admin/settings/integrations/mcp");
    const integrations = screen.getByRole("navigation", { name: "Каналы интеграции" });
    expect(within(integrations).getByRole("link", { name: "MCP" })).toHaveAttribute("aria-current", "page");
    fireEvent.click(within(integrations).getByRole("link", { name: "Почта" }));
    expect(await screen.findByRole("heading", { name: "Почта" })).toBeInTheDocument();
    expect(await screen.findByText("Почтовое восстановление отключено")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/app/admin/settings/integrations/mail");
  });

  it.each([
    ["/app/admin/inventory", ""],
    ["/app/admin/device?device=old-device", ""],
    ["/app/admin/inventory-invitations", "?action=invitation"],
  ])("moves legacy path %s into the Users workspace", async (path, search) => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith("/api/web/session/me")) {
        return jsonResponse({ status: "success", data: createAdminSession() });
      }
      return jsonResponse({ status: "error", error: "Fixture has no registry" }, 503);
    });
    const { router } = renderApp([path], fetchMock as typeof fetch);
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/app/admin/users");
      expect(router.state.location.search).toBe(search);
    });
  });

  it("renders the requester shell with Russian navigation for a single-workspace user", async () => {
    const fetchMock = createRequesterFetchMock();

    renderApp(["/app/requester"], fetchMock as typeof fetch);

    // This lazy route also resolves its dashboard queries. Cold Windows CI
    // imports can exceed Testing Library's 1s default before it becomes ready.
    expect(await screen.findByRole("heading", { name: "Мои обращения" }, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.queryByLabelText("Рабочая зона")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Меню профиля")).toBeInTheDocument();
    expect(screen.queryByText("Requester")).not.toBeInTheDocument();
    expect(screen.queryByText("Requester workspace")).not.toBeInTheDocument();
    expect(screen.getAllByText("Кабинет сотрудника").length).toBeGreaterThan(0);

    const mobileNav = screen.getByRole("navigation", { name: "Навигация заявителя" });
    expect(within(mobileNav).getByRole("link", { name: "Главная" })).toHaveAttribute("href", "/app/requester");
    expect(within(mobileNav).getByRole("link", { name: "Создать обращение" })).toHaveAttribute("href", "/app/requester/new");
    expect(within(mobileNav).getByRole("link", { name: "Мои обращения" })).toHaveAttribute("href", "/app/requester/tickets");
    expect(within(mobileNav).getByRole("link", { name: "Устройства" })).toHaveAttribute("href", "/app/requester/devices");
    expect(within(mobileNav).getByRole("link", { name: "Профиль" })).toHaveAttribute("href", "/app/requester/profile");
  });

  it("redirects known legacy requester sections to explicit routes", async () => {
    const fetchMock = createRequesterFetchMock();
    const { router } = renderApp(["/app/requester/create"], fetchMock as typeof fetch);

    await waitFor(() => expect(router.state.location.pathname).toBe("/app/requester/new"));
    expect(await screen.findByRole("heading", { name: "Категория и форма" })).toBeInTheDocument();
  });

  it("renders a requester-safe not-found page for unknown requester routes", async () => {
    const fetchMock = createRequesterFetchMock();
    const { router } = renderApp(["/app/requester/unknown-section"], fetchMock as typeof fetch);

    expect(await screen.findByRole("heading", { name: "Раздел не найден" })).toBeInTheDocument();
    expect(screen.getAllByText("Кабинет пользователя").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "Вернуться на главную" })).toHaveAttribute("href", "/app/requester");
    expect(router.state.location.pathname).toBe("/app/requester/unknown-section");
    expect(screen.queryByText("Requester workspace")).not.toBeInTheDocument();
  });

  it("opens the dedicated requester devices route", async () => {
    const fetchMock = createRequesterFetchMock();

    renderApp(["/app/requester/devices"], fetchMock as typeof fetch);

    expect(await screen.findByRole("heading", { name: "Устройства" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Привязать компьютер" })[0]).toHaveAttribute(
      "href",
      "/app/requester/devices/link",
    );
    expect(screen.queryByText("Requester workspace")).not.toBeInTheDocument();
  });

  it("opens requester help without a web session", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);

      if (url.endsWith("/api/web/session/me")) {
        return new Response("", { status: 401 });
      }

      if (url === "/public_api/ticket_forms/current?pack_key=request_forms") {
        return jsonResponse({
          status: "ok",
          pack: {
            pack_key: "request_forms",
            version: "1.0.0",
            forms: [],
          },
        });
      }

      throw new Error(`Unexpected fetch: ${url}`);
    });

    renderApp(["/app/help"], fetchMock as typeof fetch);

    expect(await screen.findByRole("heading", { name: "Создать заявку" })).toBeInTheDocument();
  });
});
