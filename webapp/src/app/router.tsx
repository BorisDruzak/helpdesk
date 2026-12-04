import { AdminTemplateCreatePage } from "../pages/admin/template-create-page";
import { AdminServiceCreatePage } from "../pages/admin/service-create-page";
import { AdminIntegrationsLayout, AdminMailIntegrationPage } from "../pages/admin/integrations-page";
import { Suspense, type ReactNode } from "react";
import { Link, Navigate, Outlet, useLocation, type RouteObject } from "react-router-dom";

import { AppShell } from "./layouts/app-shell";
import {
  AdminCenterPage,
  AdminAiIntegrationPage,
  AdminVkTeamsPage,
  AdminChangesPage,
  AdminCapabilitiesPage,
  AdminUsersPage,
  AdminFormsPage,
  AdminObserverPage,
  AdminOperationDetailPage,
  AdminPlaybooksPage,
  AdminPolicyHealthPage,
  AdminProblemsPage,
  AdminQualityPage,
  AdminRegistryPage,
  AdminRequestTemplateStudioPage,
  ApprovalConsentCenterPage,
  AdminServiceCatalogPage,
  AdminTechPage,
  HelpPage,
  ReportsPage,
  RequesterDevicesPage,
  RequesterDeviceLinkPage,
  RequesterHomePage,
  RequesterNewRequestPage,
  RequesterProfilePage,
  RequesterTicketPage,
  RequesterTicketsPage,
  RequesterTicketChatPage,
  SettingsPage,
  ServiceSettingsPage,
  TicketDetailPage,
  TicketListPage,
  TicketPassportPrintPage,
} from "./routes/lazy-pages";
import { LoginPage } from "../features/auth/login-page";
import { VkTeamsConfirmPage } from "../features/auth/vk-teams-login";
import { WorktimeConnectPage } from "../features/auth/worktime-connect-page";
import { RegisterPage } from "../features/auth/register-page";
import { useSession } from "../features/auth/session-provider";
import {
  hasManagerStudioAccess,
  hasWorkspaceAccess,
  managerServiceSettingsSections,
  resolveDefaultWorkspacePath,
  resolveLegacyManagementPath,
  type AppWorkspace
} from "../features/auth/workspace-access";
import { hasPermission } from "../features/auth/permissions";
import {
  ADMIN_INTEGRATIONS_PATH,
  ADMIN_OBSERVER_PATH,
  ADMIN_TECH_PATH,
  ADMIN_USERS_PATH,
  REQUESTER_DEVICES_PATH,
  REQUESTER_HOME_PATH,
  REQUESTER_NEW_PATH,
  REQUESTER_PROFILE_PATH,
  REQUESTER_TICKETS_PATH,
} from "./navigation";

function SessionState({
  description,
  title
}: {
  description: string;
  title: string;
}) {
  return (
    <section className="flex min-h-screen items-center justify-center bg-app px-4 py-6">
      <div className="surface-panel max-w-xl px-8 py-10 text-center">
        <p className="text-[11px] font-semibold uppercase tracking-[0.28em] text-brand-700">pc_client</p>
        <h1 className="mt-4 font-display text-3xl font-semibold tracking-tight text-slate-950">{title}</h1>
        <p className="mt-4 text-sm leading-7 text-slate-500">{description}</p>
      </div>
    </section>
  );
}

function NoWorkspacePage() {
  const { session } = useSession();

  return (
    <SessionState
      description={`Сеанс под ролью ${session?.actor_role ?? "unknown"} открыт, но для него пока не назначены новые рабочие зоны /app/*. Используйте корректную роль или дождитесь следующего среза доступа.`}
      title="Для этой роли рабочая зона пока не назначена"
    />
  );
}

function WorkspaceFallback() {
  return (
    <SessionState
      description="Подгружаем нужный раздел и данные для этой рабочей области."
      title="Загружаем рабочую область"
    />
  );
}

function PublicPageFallback() {
  return (
    <SessionState
      description="Подгружаем страницу обращения и публичный контракт тикета."
      title="Загружаем страницу"
    />
  );
}

function PublicPage({ children }: { children: ReactNode }) {
  return <Suspense fallback={<PublicPageFallback />}>{children}</Suspense>;
}

function ProtectedWorkspaceLayout() {
  const location = useLocation();
  const { session, status } = useSession();

  if (status === "loading") {
    return (
      <SessionState
        description="Поднимаем web boundary и проверяем доступ к нужной рабочей зоне."
        title="Проверяем сессию"
      />
    );
  }

  if (status === "anonymous") {
    const nextPath = `${location.pathname}${location.search}${location.hash}`;
    return <Navigate replace to={`/app/login?next=${encodeURIComponent(nextPath)}`} />;
  }

  if (!resolveDefaultWorkspacePath(session)) {
    return (
      <AppShell>
        <NoWorkspacePage />
      </AppShell>
    );
  }

  return (
    <AppShell>
      <Suspense fallback={<WorkspaceFallback />}>
        <Outlet />
      </Suspense>
    </AppShell>
  );
}

function WorkspaceIndexRedirect() {
  const { session } = useSession();
  const defaultPath = resolveDefaultWorkspacePath(session);

  if (!defaultPath) {
    return <NoWorkspacePage />;
  }

  return <Navigate replace to={defaultPath} />;
}

type WorkspaceAccessGateProps = {
  permission?: string;
  managerAccess?: string | false;
  workspace: AppWorkspace;
  children: ReactNode;
};

function WorkspaceAccessGate({ permission, managerAccess, workspace, children }: WorkspaceAccessGateProps) {
  const { session } = useSession();
  const managerAllowed = session?.actor_role !== "manager" || managerAccess === undefined ||
    (managerAccess !== false && hasPermission(session, managerAccess));

  if (managerAllowed && hasWorkspaceAccess(session, workspace) && (!permission || hasPermission(session, permission))) {
    return <>{children}</>;
  }

  const defaultPath = resolveDefaultWorkspacePath(session);
  if (!defaultPath) {
    return <NoWorkspacePage />;
  }

  return <Navigate replace to={defaultPath} />;
}

function LegacyRouteRedirect({ target }: { target: string }) {
  const location = useLocation();
  return <Navigate replace to={`${target}${location.search}${location.hash}`} />;
}

function AdminUsersRoute() {
  const { session } = useSession();
  return <AdminUsersPage canManageInvitations={session?.actor_role === "admin"} />;
}

function ScenarioStudioAccessGate({ children, authoring = false }: { children: ReactNode; authoring?: boolean }) {
  const { session } = useSession();
  if (hasManagerStudioAccess(session) || (!authoring && session?.actor_role === "auditor")) return <>{children}</>;
  return <WorkspaceAccessGate workspace="admin">{children}</WorkspaceAccessGate>;
}

function LegacyManagementRedirect() {
  const { pathname, search, hash } = useLocation();
  return <Navigate replace to={resolveLegacyManagementPath(pathname + search + hash) ?? "/app/tickets"} />;
}

function ServiceSettingsRoute() {
  const { session } = useSession();
  const sections = managerServiceSettingsSections(session);
  if (sections.length) return <ServiceSettingsPage sections={sections} />;
  return <WorkspaceAccessGate workspace="admin"><ServiceSettingsPage /></WorkspaceAccessGate>;
}

function RequesterNotFoundPage() {
  return (
    <section aria-labelledby="requester-not-found-title" className="mx-auto max-w-3xl px-4 py-10">
      <p className="workspace-boot__eyebrow">Кабинет пользователя</p>
      <h1 className="mt-2 text-2xl font-semibold text-slate-950" id="requester-not-found-title">Раздел не найден</h1>
      <p className="mt-3 text-sm leading-6 text-slate-600">
        Этот раздел кабинета недоступен или был перенесен. Перейдите на главную страницу кабинета пользователя.
      </p>
      <Link className="mt-5 inline-flex items-center justify-center rounded-panel bg-brand-700 px-4 py-2 text-sm font-semibold text-white" to={REQUESTER_HOME_PATH}>
        Вернуться на главную
      </Link>
    </section>
  );
}

export const appRoutes: RouteObject[] = [
  {
    path: "/app",
    children: [
      {
        path: "login",
        element: <LoginPage />
      },
      {
        path: "auth/vk-teams",
        element: <VkTeamsConfirmPage />
      },
      {
        path: "register",
        element: <RegisterPage />
      },
      {path:"worktime/connect",element:<WorktimeConnectPage/>},
      {
        path: "help",
        element: (
          <PublicPage>
            <HelpPage />
          </PublicPage>
        )
      },
      {
        path: "ticket",
        element: (
          <PublicPage>
            <RequesterTicketPage />
          </PublicPage>
        )
      },
      {
        path: "ticket/:ticketId",
        element: (
          <PublicPage>
            <RequesterTicketPage />
          </PublicPage>
        )
      },
      {
        element: <ProtectedWorkspaceLayout />,
        children: [
          {
            index: true,
            element: <WorkspaceIndexRedirect />
          },
          {
            path: "requester",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <RequesterHomePage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "requester/new",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <RequesterNewRequestPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "requester/tickets",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <RequesterTicketsPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "requester/tickets/:ticketId",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <RequesterTicketChatPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "requester/profile",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <RequesterProfilePage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "requester/profile/setup",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <RequesterProfilePage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "requester/devices",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <RequesterDevicesPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "requester/devices/link",
            element: <WorkspaceAccessGate workspace="requester"><RequesterDeviceLinkPage /></WorkspaceAccessGate>
          },
          {
            path: "requester/create",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <LegacyRouteRedirect target={REQUESTER_NEW_PATH} />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "requester/dashboard",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <LegacyRouteRedirect target={REQUESTER_HOME_PATH} />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "requester/device",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <LegacyRouteRedirect target={REQUESTER_DEVICES_PATH} />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "requester/overview",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <LegacyRouteRedirect target={REQUESTER_HOME_PATH} />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "requester/requests",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <LegacyRouteRedirect target={REQUESTER_TICKETS_PATH} />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "requester/*",
            element: (
              <WorkspaceAccessGate workspace="requester">
                <RequesterNotFoundPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "support",
            element: (
              <WorkspaceAccessGate workspace="support">
                <Navigate to="/app/tickets" replace />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "support/advanced",
            element: (
              <WorkspaceAccessGate workspace="support" managerAccess={false}>
                <Navigate to="/app/tickets?view=actions" replace />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "support/approvals",
            element: (
              <WorkspaceAccessGate workspace="support" managerAccess={false}>
                <ApprovalConsentCenterPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "tickets",
            element: (
              <WorkspaceAccessGate workspace="support" managerAccess={"ticket.queue.view"}>
                <TicketListPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "tickets/:ticketId",
            element: (
              <WorkspaceAccessGate workspace="support" managerAccess={"ticket.detail.view"}>
                <TicketDetailPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "tickets/:ticketId/passport/print",
            element: (
              <WorkspaceAccessGate workspace="support" managerAccess={false}>
                <TicketPassportPrintPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "reports",
            element: (
              <WorkspaceAccessGate workspace="support" managerAccess={"reports.view"}>
                <ReportsPage />
              </WorkspaceAccessGate>
            )
          },
          ...["management", "management/services", "management/reports"].map((path) => ({
            path,
            element: <LegacyManagementRedirect />,
          })),
          {
            path: "settings",
            element: (
              <WorkspaceAccessGate workspace="support">
                <SettingsPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "admin",
            element: (
              <WorkspaceAccessGate workspace="admin">
                <AdminCenterPage />
              </WorkspaceAccessGate>
            )
          },
          ...["admin/inventory", "admin/device"].map((path) => ({
            path,
            element: <WorkspaceAccessGate workspace="admin"><Navigate replace to={ADMIN_USERS_PATH} /></WorkspaceAccessGate>,
          })),
          {
            path: "admin/operations/:operationId",
            element: (
              <WorkspaceAccessGate workspace="admin">
                <AdminOperationDetailPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "admin/access",
            element: (
              <WorkspaceAccessGate workspace="admin">
                <Navigate replace to="/app/admin/users?tab=access" />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "admin/users",
            element: <WorkspaceAccessGate workspace="admin" permission="admin.access.view"><AdminUsersRoute /></WorkspaceAccessGate>
          },
          {
            path: "admin/registry",
            element: (
              <WorkspaceAccessGate workspace="admin">
                <AdminRegistryPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "admin/capabilities",
            element: (
              <WorkspaceAccessGate workspace="admin">
                <AdminCapabilitiesPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "admin/forms/new",
            element: <WorkspaceAccessGate workspace="admin"><AdminTemplateCreatePage /></WorkspaceAccessGate>
          },
          {
            path: "admin/forms",
            element: (
              <WorkspaceAccessGate workspace="admin">
                <AdminFormsPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "admin/request-template-studio",
            element: (
              <ScenarioStudioAccessGate>
                <AdminRequestTemplateStudioPage />
              </ScenarioStudioAccessGate>
            )
          },
          {
            path: "admin/request-template-studio/services/new",
              element: <ScenarioStudioAccessGate authoring><AdminServiceCreatePage /></ScenarioStudioAccessGate>
            },
            {
              path: "admin/request-template-studio/services/:offeringCode",
            element: <ScenarioStudioAccessGate><AdminRequestTemplateStudioPage /></ScenarioStudioAccessGate>
          },
          {
            path: "admin/service-catalog/offerings/:offeringCode",
            element: <WorkspaceAccessGate workspace="admin"><AdminServiceCatalogPage /></WorkspaceAccessGate>
          },
          {
            path: "admin/service-catalog",
            element: (
              <WorkspaceAccessGate workspace="admin">
                <AdminServiceCatalogPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "admin/policy-health",
            element: (
              <WorkspaceAccessGate workspace="admin">
                <AdminPolicyHealthPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "admin/inventory-invitations",
            element: <WorkspaceAccessGate workspace="admin"><Navigate replace to={`${ADMIN_USERS_PATH}?action=invitation`} /></WorkspaceAccessGate>,
          },
          {
            path: "admin/quality",
            element: (
              <WorkspaceAccessGate workspace="admin">
                <AdminQualityPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "admin/problems",
            element: (
              <WorkspaceAccessGate workspace="admin">
                <AdminProblemsPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "admin/changes",
            element: (
              <WorkspaceAccessGate workspace="admin">
                <AdminChangesPage />
              </WorkspaceAccessGate>
            )
          },
          {
            path: "admin/playbooks",
            element: (
              <WorkspaceAccessGate workspace="admin">
                <AdminPlaybooksPage />
              </WorkspaceAccessGate>
            )
          },
          ...[
            ["admin/observer", ADMIN_OBSERVER_PATH],
            ["admin/tech", ADMIN_TECH_PATH],
            ["admin/ai-integration", `${ADMIN_INTEGRATIONS_PATH}/mcp`],
            ["admin/vk-teams", `${ADMIN_INTEGRATIONS_PATH}/vk-teams`],
          ].map(([path, target]) => ({
            path,
            element: <WorkspaceAccessGate workspace="admin"><LegacyRouteRedirect target={target} /></WorkspaceAccessGate>,
          })),
          {
            path: "admin/settings/status",
            element: <WorkspaceAccessGate workspace="admin"><AdminCenterPage /></WorkspaceAccessGate>,
          },
          {
            path: "admin/settings/observer",
            element: <WorkspaceAccessGate workspace="admin" permission="admin.observer.view"><AdminObserverPage /></WorkspaceAccessGate>,
          },
          {
            path: "admin/settings/tech",
            element: <WorkspaceAccessGate workspace="admin" permission="admin.observer.view"><AdminTechPage /></WorkspaceAccessGate>,
          },
          {
            path: "admin/settings/integrations",
            element: <WorkspaceAccessGate workspace="admin"><AdminIntegrationsLayout /></WorkspaceAccessGate>,
            children: [
              { index: true, element: <LegacyRouteRedirect target={`${ADMIN_INTEGRATIONS_PATH}/vk-teams`} /> },
              { path: "vk-teams", element: <AdminVkTeamsPage /> },
              { path: "mail", element: <AdminMailIntegrationPage /> },
              {
                path: "mcp",
                element: <WorkspaceAccessGate workspace="admin" permission="admin.observer.view"><AdminAiIntegrationPage /></WorkspaceAccessGate>,
              },
            ],
          },
          {
            path: "admin/settings",
            element: <ServiceSettingsRoute />,
          }
        ]
      }
    ]
  }
];
