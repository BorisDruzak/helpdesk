import { describe, expect, it } from "vitest";

import {
  ADMIN_HOME_PATH,
  REQUESTER_HOME_PATH,
  REQUESTER_NEW_PATH,
  REQUESTER_TICKETS_PATH,
  SUPPORT_HOME_PATH,
  findFirstVisibleDomainItem,
  getActiveNavItem,
  getActiveWorkspace,
  getVisibleNavigationItems,
  getVisibleNavigationDomains,
  isWorkspacePath,
} from "./navigation";
import {
  readWorkspaceHistoryPath,
  resolveNextWorkspacePath,
  resolveWorkspaceSwitchPath,
  writeWorkspaceHistoryPath,
} from "../features/auth/workspace-access";

const fullAdminPermissions = [
  "admin.access.view",
  "admin.forms.view",
  "admin.inventory.view",
  "admin.modules.view",
  "admin.observer.view",
  "admin.playbooks.view",
  "admin.registry.view",
  "settings.view",
  "workspace.admin.view",
];

const fullSession = {
  user_login: "admin1",
  actor_role: "admin",
  auth_type: "ui_token",
  default_workspace: "admin",
  available_workspaces: ["admin", "support"],
  permissions: ["reports.view", "ticket.queue.view", "workspace.support.view", ...fullAdminPermissions],
};

describe("navigation helpers", () => {
  it("owns people and access in Users and reference records in Registries", () => {
    const items = getVisibleNavigationItems("admin", fullAdminPermissions);
    expect(items.find(item => item.to === "/app/admin/users")?.label).toBe("Пользователи");
    expect(items.find(item => item.to === "/app/admin/registry")?.label).toBe("Реестры");
    expect(items.some(item => item.to === "/app/admin/access")).toBe(false);
    expect(getActiveNavItem("/app/admin/users?person=person-1")?.label).toBe("Пользователи");
    expect(getActiveNavItem("/app/admin/access")?.label).toBe("Пользователи");
  });
  it("makes the compact queue primary and keeps the old center as an advanced entry", () => {
    const items = getVisibleNavigationItems("support", ["ticket.queue.view"]);
    expect(items.find(item => item.isWorkspaceHome)?.label).toBe("Очередь обращений");
    expect(items.find(item => item.isWorkspaceHome)?.to).toBe("/app/tickets");
    expect(items.filter(item => ["/app/tickets", "/app/support"].includes(item.to))).toHaveLength(1);
    expect(getActiveNavItem("/app/support")?.label).toBe("Очередь обращений");
    expect(items.some(item => item.to === "/app/support/advanced")).toBe(false);
    expect(getActiveNavItem("/app/support/advanced")?.label).toBe("Очередь обращений");
    expect(getActiveWorkspace("/app/support/advanced")).toBe("support");
  });
  it("hides expert form and policy entry points while retaining permission-checked deep links", () => {
    const visible = getVisibleNavigationItems("admin", fullAdminPermissions);
    expect(visible.some(item => ["/app/admin/forms", "/app/admin/policy-health"].includes(item.to))).toBe(false);
    expect(getActiveNavItem("/app/admin/forms",fullAdminPermissions)?.label).toBe("Конструктор форм");
    expect(getActiveNavItem("/app/admin/forms",[])?.label).toBeUndefined();
  });
  it("detects workspace and active nav item for nested routes without query/hash noise", () => {
    expect(getActiveWorkspace("/app/tickets/T-1/passport/print?mode=full#top")).toBe("support");
    expect(getActiveWorkspace("/app/admin/settings/observer?status=failed")).toBe("admin");
    expect(getActiveWorkspace("/app/kb")).toBeNull();
    expect(getActiveWorkspace("/app/help")).toBeNull();

    expect(getActiveNavItem("/app/tickets/T-1/passport/print")?.label).toBe("Очередь обращений");
    expect(getActiveNavItem("/app/admin/users?person=p1&card_tab=devices")?.label).toBe("Пользователи");
    expect(getActiveNavItem("/app/admin/policy-health?service=mail")?.label).toBe("Проверка политик");
  });

  it("filters admin domain groups by permissions and hides empty groups", () => {
    const domains = getVisibleNavigationDomains("admin", ["admin.access.view"]);

    expect(domains.map((domain) => domain.label)).toEqual(["Техническая поддержка"]);
    expect(domains[0]?.items.map((item) => item.label)).toEqual(["Пользователи"]);
  });

  it("returns the first available item inside a domain with permission filtering", () => {
    expect(findFirstVisibleDomainItem("catalog-intake", fullAdminPermissions)?.to).toBe(
      "/app/admin/request-template-studio",
    );
    expect(findFirstVisibleDomainItem("catalog-intake", [])).toBeNull();
  });

  it("groups admin tools under technical support, services and settings", () => {
    const domains = getVisibleNavigationDomains("admin", fullAdminPermissions);
    expect(domains.map(({ label }) => label)).toEqual(["Техническая поддержка", "Услуги", "Настройки"]);
    expect(domains[0]?.items.map(({ label }) => label)).toEqual([
      "Пользователи", "Реестры", "Качество", "Проблемы", "Изменения",
    ]);
    expect(domains[1]?.items.map(({ label }) => label)).toEqual([
      "Студия обращений", "Возможности", "Сценарии",
    ]);
    expect(getVisibleNavigationItems("admin", fullAdminPermissions, { includeWorkspaceHome: true })
      .find(({ isWorkspaceHome }) => isWorkspaceHome)?.label).toBe("Состояние системы");
  });

  it("gives technical settings one active item per route", () => {
    const domains = getVisibleNavigationDomains("admin", fullAdminPermissions);
    const settings = domains.find(({ label }) => label === "Настройки");
    expect(settings?.items.map(({ label }) => label)).toEqual([
      "Состояние", "Техпанель", "Журнал Observer", "Интеграции", "Настройки службы",
    ]);
    expect(getActiveNavItem("/app/admin/settings/tech?tab=logs", fullAdminPermissions)?.label).toBe("Техпанель");
    expect(getActiveNavItem("/app/admin/settings/integrations/mail", fullAdminPermissions)?.label).toBe("Интеграции");
    expect(getActiveNavItem("/app/admin/settings?tab=mail", fullAdminPermissions)?.label).toBe("Настройки службы");
  });

  it("links a manager to the shared support tools and scoped authoring/settings surfaces", () => {
    const permissions = ["workspace.support.view", "service.catalog.author", "reports.view", "ticket.queue.view", "ticket.detail.view", "settings.view", "settings.manage_queues", "settings.manage_routing"];
    const items = getVisibleNavigationItems("support", permissions, { includeWorkspaceHome: true, isManager: true });
    expect(items.map(({ to }) => to)).toEqual([
      "/app/tickets", "/app/admin/request-template-studio", "/app/reports", "/app/settings", "/app/admin/settings",
    ]);
    expect(getVisibleNavigationItems("admin", permissions, { isManager: true })).toEqual([]);
  });

  it("preserves old manager bookmarks as login destinations on the shared screens", () => {
    const session = { ...fullSession, actor_role: "manager", default_workspace: "support", available_workspaces: ["support"],
      permissions: ["workspace.support.view", "ticket.queue.view", "ticket.detail.view", "reports.view", "service.catalog.author"] };
    expect(resolveNextWorkspacePath("/app/management?ticket=T-17#history", session)).toBe("/app/tickets/T-17#history");
    expect(resolveNextWorkspacePath("/app/management/reports", session)).toBe("/app/reports");
    expect(resolveNextWorkspacePath("/app/management/services?service=it", session)).toBe("/app/admin/request-template-studio?service=it");
    expect(resolveNextWorkspacePath("/app/admin/request-template-studio/services/new", session)).toBe("/app/admin/request-template-studio/services/new");
    expect(resolveNextWorkspacePath("/app/admin/settings/observer", session)).toBe(SUPPORT_HOME_PATH);
  });

  it("recognizes workspace-owned paths without including public requester routes", () => {
    expect(SUPPORT_HOME_PATH).toBe("/app/support");
    expect(ADMIN_HOME_PATH).toBe("/app/admin");
    expect(REQUESTER_HOME_PATH).toBe("/app/requester");
    expect(REQUESTER_NEW_PATH).toBe("/app/requester/new");
    expect(REQUESTER_TICKETS_PATH).toBe("/app/requester/tickets");
    expect(isWorkspacePath("/app/knowledge?query=printer", "support")).toBe(false);
    expect(isWorkspacePath("/app/kb", "requester")).toBe(false);
    expect(isWorkspacePath("/app/admin/forms#policy", "admin")).toBe(true);
    expect(isWorkspacePath("/app/help", "support")).toBe(false);
    expect(isWorkspacePath("/app/ticket/T-1", "support")).toBe(false);
  });

  it("exposes Russian requester navigation for explicit cabinet routes", () => {
    const requesterPermissions = ["workspace.requester.view"];
    const items = getVisibleNavigationItems("requester", requesterPermissions, { includeWorkspaceHome: true });

    expect(items.map((item) => item.label)).toEqual([
      "Главная",
      "Создать обращение",
      "Мои обращения",
      "Устройства",
      "Профиль",
    ]);
    expect(items.find((item) => item.to === REQUESTER_NEW_PATH)?.isPrimary).toBe(true);
    expect(getActiveNavItem("/app/requester/new", requesterPermissions)?.label).toBe("Создать обращение");
    expect(getActiveNavItem("/app/requester/tickets/T-42", requesterPermissions)?.label).toBe("Мои обращения");
    expect(getActiveNavItem("/app/requester/devices/link", requesterPermissions)?.label).toBe("Устройства");
  });

  it("stores and resolves workspace switch targets with safe fallbacks", () => {
    const storage = new Map<string, string>();
    const localStorageLike = {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => storage.set(key, value),
    };

    expect(readWorkspaceHistoryPath("support", null)).toBeNull();
    writeWorkspaceHistoryPath("support", "/app/help", localStorageLike);
    expect(readWorkspaceHistoryPath("support", localStorageLike)).toBeNull();

    writeWorkspaceHistoryPath("support", "/app/reports?view=summary", localStorageLike);
    writeWorkspaceHistoryPath("admin", "/app/admin/forms#routing", localStorageLike);

    expect(resolveWorkspaceSwitchPath("support", fullSession, localStorageLike)).toBe(
      "/app/reports?view=summary",
    );
    expect(resolveWorkspaceSwitchPath("admin", fullSession, localStorageLike)).toBe(
      "/app/admin/forms#routing",
    );

    writeWorkspaceHistoryPath("admin", "/app/admin/settings/observer", localStorageLike);
    expect(resolveWorkspaceSwitchPath("admin", { ...fullSession, permissions: [] }, localStorageLike)).toBe(
      ADMIN_HOME_PATH,
    );
  });

  it("keeps requester profile setup next path after account registration", () => {
    expect(
      resolveNextWorkspacePath(
        "/app/requester/profile/setup?next=%2Fapp%2Frequester%2Fdevices",
        {
          ...fullSession,
          default_workspace: "requester",
          available_workspaces: ["requester"],
          permissions: ["workspace.requester.view"],
        },
      ),
    ).toBe("/app/requester/profile/setup?next=%2Fapp%2Frequester%2Fdevices");
  });
});
