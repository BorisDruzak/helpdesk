import type { LucideIcon } from "lucide-react";
import {
  BarChart3,
  Bot,
  Building2,
  ClipboardCheck,
  FileSearch,
  FolderKanban,
  Gauge,
  Home,
  KeyRound,
  Layers3,
  MonitorCog,
  PlusCircle,
  Radar,
  Route,
  Server,
  Settings2,
  Ticket,
  UserRound,
  Workflow,
} from "lucide-react";

import { hasPermission } from "../features/auth/permissions";

export const SUPPORT_HOME_PATH = "/app/support";
export const ADMIN_HOME_PATH = "/app/admin";
export const ADMIN_USERS_PATH = "/app/admin/users";
export const ADMIN_SETTINGS_PATH = "/app/admin/settings";
export const ADMIN_STATUS_PATH = `${ADMIN_SETTINGS_PATH}/status`;
export const ADMIN_TECH_PATH = `${ADMIN_SETTINGS_PATH}/tech`;
export const ADMIN_OBSERVER_PATH = `${ADMIN_SETTINGS_PATH}/observer`;
export const ADMIN_INTEGRATIONS_PATH = `${ADMIN_SETTINGS_PATH}/integrations`;
export const MANAGEMENT_HOME_PATH = "/app/management";
export const MANAGEMENT_SERVICES_PATH = "/app/management/services";
export const MANAGEMENT_REPORTS_PATH = "/app/management/reports";
export const REQUESTER_HOME_PATH = "/app/requester";
export const REQUESTER_NEW_PATH = "/app/requester/new";
export const REQUESTER_TICKETS_PATH = "/app/requester/tickets";
export const REQUESTER_PROFILE_PATH = "/app/requester/profile";
export const REQUESTER_PROFILE_SETUP_PATH = "/app/requester/profile/setup";
export const REQUESTER_DEVICES_PATH = "/app/requester/devices";
export const REQUESTER_DEVICES_LINK_PATH = "/app/requester/devices/link";

export type AppWorkspaceId = "support" | "admin" | "requester" | "management";
export type AppDomainId =
  | "support-primary"
  | "requester-primary"
  | "management-primary"
  | "catalog-intake"
  | "service-management"
  | "system";

export type AppNavItem = {
  hidden?: boolean;
  activePatterns?: string[];
  exact?: boolean;
  description: string;
  domainId: AppDomainId;
  icon: LucideIcon;
  isPrimary?: boolean;
  isWorkspaceHome?: boolean;
  label: string;
  order: number;
  permission?: string;
  requiresDeviceContext?: boolean;
  section: AppWorkspaceId;
  shortLabel?: string;
  to: string;
  workspace: AppWorkspaceId;
};

export type AppNavigationDomain = {
  description: string;
  icon: LucideIcon;
  id: AppDomainId;
  label: string;
  order: number;
  workspace: AppWorkspaceId;
};

export type VisibleNavigationDomain = AppNavigationDomain & {
  items: AppNavItem[];
};

export const appNavigationDomains: AppNavigationDomain[] = [
  {
    id: "requester-primary",
    workspace: "requester",
    label: "Кабинет пользователя",
    description: "Обращения, устройства и профиль",
    icon: UserRound,
    order: 5,
  },
  {
    id: "support-primary",
    workspace: "support",
    label: "Support",
    description: "Рабочая зона оператора",
    icon: Ticket,
    order: 10,
  },
  {
    id: "management-primary",
    workspace: "management",
    label: "Управление поддержкой",
    description: "Обращения, услуги и отчёты",
    icon: ClipboardCheck,
    order: 10,
  },
  {
    id: "service-management",
    workspace: "admin",
    label: "Техническая поддержка",
    description: "Пользователи, реестры и управление поддержкой",
    icon: Ticket,
    order: 10,
  },
  {
    id: "catalog-intake",
    workspace: "admin",
    label: "Услуги",
    description: "Студия обращений и сценарии диагностики",
    icon: FolderKanban,
    order: 20,
  },
  {
    id: "system",
    workspace: "admin",
    label: "Настройки",
    description: "Состояние, журнал и интеграции",
    icon: Settings2,
    order: 30,
  },
];

export const appNavigation: AppNavItem[] = [
  {
    label: "Главная",
    description: "Сводка, готовность профиля и последние обращения",
    icon: Home,
    section: "requester",
    workspace: "requester",
    domainId: "requester-primary",
    to: REQUESTER_HOME_PATH,
    permission: "workspace.requester.view",
    order: 10,
    isWorkspaceHome: true,
  },
  {
    label: "Создать обращение",
    description: "Новое обращение через безопасную форму",
    icon: PlusCircle,
    section: "requester",
    workspace: "requester",
    domainId: "requester-primary",
    to: REQUESTER_NEW_PATH,
    permission: "workspace.requester.view",
    order: 20,
    isPrimary: true,
  },
  {
    label: "Мои обращения",
    description: "Список обращений и история переписки",
    icon: Ticket,
    section: "requester",
    workspace: "requester",
    domainId: "requester-primary",
    to: REQUESTER_TICKETS_PATH,
    activePatterns: ["/app/requester/tickets/*"],
    permission: "workspace.requester.view",
    order: 30,
  },
  {
    label: "Устройства",
    description: "Привязанные компьютеры и подключение по коду",
    icon: MonitorCog,
    section: "requester",
    workspace: "requester",
    domainId: "requester-primary",
    to: REQUESTER_DEVICES_PATH,
    activePatterns: ["/app/requester/devices/*"],
    permission: "workspace.requester.view",
    order: 40,
  },
  {
    label: "Профиль",
    description: "Контакты и отдел сотрудника",
    icon: UserRound,
    section: "requester",
    workspace: "requester",
    domainId: "requester-primary",
    to: REQUESTER_PROFILE_PATH,
    activePatterns: ["/app/requester/profile/*"],
    permission: "workspace.requester.view",
    order: 50,
  },
  {
    label: "Очередь обращений",
    description: "Компактная очередь и работа с обращениями",
    icon: ClipboardCheck,
    section: "support",
    workspace: "support",
    domainId: "support-primary",
    to: "/app/tickets",
    activePatterns: ["/app/tickets/*", SUPPORT_HOME_PATH, "/app/support/advanced"],
    permission: "ticket.queue.view",
    order: 10,
    isPrimary: true,
    isWorkspaceHome: true,
  },
  {
    label: "Согласования",
    description: "Подтверждения руководителя и согласие пользователя на действия",
    icon: KeyRound,
    section: "support",
    workspace: "support",
    domainId: "support-primary",
    to: "/app/support/approvals",
    permission: "ticket.queue.view",
    activePatterns: ["/app/support/approvals/*"],
    order: 30,
  },
  {
    label: "Отчёты",
    description: "KPI, сроки ответа и динамика",
    icon: BarChart3,
    section: "support",
    workspace: "support",
    domainId: "support-primary",
    to: "/app/reports",
    permission: "workspace.support.view",
    order: 40,
  },
  {
    label: "Мои настройки",
    description: "Личные уведомления и рабочее место",
    icon: Settings2,
    section: "support",
    workspace: "support",
    domainId: "support-primary",
    to: "/app/settings",
    permission: "workspace.support.view",
    order: 50,
  },
  {
    label: "Обращения",
    description: "Статусы, исполнители и ход работы",
    icon: Ticket,
    section: "management",
    workspace: "management",
    domainId: "management-primary",
    to: MANAGEMENT_HOME_PATH,
    permission: "workspace.management.view",
    order: 10,
    isWorkspaceHome: true,
  },
  {
    label: "Услуги",
    description: "Черновики услуг поддержки",
    icon: FolderKanban,
    section: "management",
    workspace: "management",
    domainId: "management-primary",
    to: MANAGEMENT_SERVICES_PATH,
    permission: "service.catalog.author",
    order: 20,
  },
  {
    label: "Отчёты",
    description: "Показатели работы технической поддержки",
    icon: BarChart3,
    section: "management",
    workspace: "management",
    domainId: "management-primary",
    to: MANAGEMENT_REPORTS_PATH,
    permission: "reports.view",
    order: 30,
  },
  {
    label: "Состояние системы",
    description: "Ресурсы сервера и состояние компонентов",
    icon: Gauge,
    section: "admin",
    workspace: "admin",
    domainId: "system",
    to: ADMIN_HOME_PATH,
    permission: "workspace.admin.view",
    order: 0,
    isPrimary: true,
    isWorkspaceHome: true,
  },
  {
    label: "Студия обращений",
    description: "Главный путь настройки типов обращений",
    icon: ClipboardCheck,
    isPrimary: true,
    section: "admin",
    workspace: "admin",
    domainId: "catalog-intake",
    to: "/app/admin/request-template-studio",
    permission: "admin.forms.view",
    order: 10,
  },
  {
    label: "Конструктор форм",
    hidden: true,
    description: "Экспертный раздел",
    icon: Workflow,
    section: "admin",
    workspace: "admin",
    domainId: "catalog-intake",
    to: "/app/admin/forms",
    permission: "admin.forms.view",
    order: 30,
  },
  {
    label: "Проверка политик",
    hidden: true,
    description: "Экспертная диагностика",
    icon: ClipboardCheck,
    section: "admin",
    workspace: "admin",
    domainId: "catalog-intake",
    to: "/app/admin/policy-health",
    permission: "admin.forms.view",
    order: 40,
  },
  {
    label: "Возможности",
    description: "Диагностические проверки и поставщики данных",
    icon: Layers3,
    section: "admin",
    workspace: "admin",
    domainId: "catalog-intake",
    to: "/app/admin/capabilities",
    permission: "admin.modules.view",
    order: 50,
  },
  {
    label: "Сценарии",
    description: "Настройка сценариев диагностики для обращений",
    icon: Route,
    section: "admin",
    workspace: "admin",
    domainId: "catalog-intake",
    to: "/app/admin/playbooks",
    permission: "admin.playbooks.view",
    order: 60,
  },
  {
    label: "Качество",
    description: "Оценки пользователей, повторные открытия, проверки и улучшения",
    icon: BarChart3,
    section: "admin",
    workspace: "admin",
    domainId: "service-management",
    to: "/app/admin/quality",
    permission: "admin.forms.view",
    order: 30,
  },
  {
    label: "Проблемы",
    description: "Кандидаты, RCA, известные ошибки и обходы",
    icon: FileSearch,
    section: "admin",
    workspace: "admin",
    domainId: "service-management",
    to: "/app/admin/problems",
    permission: "admin.forms.view",
    order: 40,
  },
  {
    label: "Изменения",
    description: "Риски, согласования, окна, задачи и PIR",
    icon: Workflow,
    section: "admin",
    workspace: "admin",
    domainId: "service-management",
    to: "/app/admin/changes",
    permission: "admin.forms.view",
    order: 50,
  },
  {
    label: "Пользователи",
    description: "Профили, учётные записи и закреплённые устройства",
    icon: UserRound,
    section: "admin",
    workspace: "admin",
    domainId: "service-management",
    to: ADMIN_USERS_PATH,
    activePatterns: ["/app/admin/access"],
    permission: "admin.access.view",
    order: 10,
  },
  {
    label: "Реестры",
    description: "Наборы данных и справочники поддержки",
    icon: Building2,
    section: "admin",
    workspace: "admin",
    domainId: "service-management",
    to: "/app/admin/registry",
    permission: "admin.registry.view",
    order: 20,
  },
  {
    label: "Состояние",
    description: "Нагрузка, память и работа компонентов",
    icon: Gauge,
    section: "admin",
    workspace: "admin",
    domainId: "system",
    to: ADMIN_STATUS_PATH,
    permission: "workspace.admin.view",
    order: 10,
  },
  {
    label: "Техпанель",
    description: "Диагностика сервера, PostgreSQL и Endpoint",
    icon: Server,
    section: "admin",
    workspace: "admin",
    domainId: "system",
    to: ADMIN_TECH_PATH,
    permission: "admin.observer.view",
    order: 20,
  },
  {
    label: "Журнал Observer",
    description: "Трассы, ошибки и деградации",
    icon: Radar,
    section: "admin",
    workspace: "admin",
    domainId: "system",
    to: ADMIN_OBSERVER_PATH,
    permission: "admin.observer.view",
    order: 30,
  },
  {
    label: "Интеграции",
    description: "VK Teams, почта и MCP",
    icon: Bot,
    section: "admin",
    workspace: "admin",
    domainId: "system",
    to: ADMIN_INTEGRATIONS_PATH,
    permission: "workspace.admin.view",
    order: 40,
  },
  {
    label: "Настройки службы",
    description: "Общие политики и параметры службы",
    icon: Settings2,
    section: "admin",
    workspace: "admin",
    domainId: "system",
    to: ADMIN_SETTINGS_PATH,
    permission: "settings.view",
    order: 50,
    exact: true,
  },
];

export function canUseNavigationItemInContext(_item: AppNavItem, _path: string): boolean {
  return true;
}

export function resolveNavigationItemTarget(item: AppNavItem, _path: string): string | null {
  return item.to;
}

function normalizePath(path: string) {
  const withoutHash = path.split("#", 1)[0] ?? path;
  const withoutQuery = withoutHash.split("?", 1)[0] ?? withoutHash;
  if (withoutQuery.length > 1) {
    return withoutQuery.replace(/\/+$/, "");
  }
  return withoutQuery || "/";
}

function canShowItem(item: AppNavItem, permissions: string[]) {
  return !item.permission || hasPermission({ permissions }, item.permission);
}

function sortByOrder<T extends { order: number }>(items: T[]) {
  return [...items].sort((left, right) => left.order - right.order);
}

function pathMatchesPattern(pathname: string, pattern: string) {
  if (pattern.endsWith("/*")) {
    const base = pattern.slice(0, -2);
    return pathname === base || pathname.startsWith(`${base}/`);
  }

  return pathname === pattern;
}

export function getActiveWorkspace(path: string): AppWorkspaceId | null {
  const pathname = normalizePath(path);

  if (
    pathname === REQUESTER_HOME_PATH ||
    pathname.startsWith("/app/requester/")
  ) {
    return "requester";
  }

  if (pathname === SUPPORT_HOME_PATH || pathname.startsWith("/app/support/") || pathname.startsWith("/app/tickets") || pathname === "/app/reports" || pathname === "/app/settings") {
    return "support";
  }

  if (pathname === MANAGEMENT_HOME_PATH || pathname.startsWith(`${MANAGEMENT_HOME_PATH}/`)) {
    return "management";
  }

  if (pathname === ADMIN_HOME_PATH || pathname.startsWith("/app/admin/")) {
    return "admin";
  }

  return null;
}

export function isAdminRoute(pathname: string) {
  return getActiveWorkspace(pathname) === "admin";
}

export function isWorkspacePath(path: string, workspace: AppWorkspaceId): boolean {
  return getActiveWorkspace(path) === workspace;
}

export function isNavItemActive(item: AppNavItem, path: string) {
  const pathname = normalizePath(path);
  const itemPath = normalizePath(item.to);

  if (item.activePatterns?.some((pattern) => pathMatchesPattern(pathname, pattern))) {
    return true;
  }

  if (item.isWorkspaceHome || item.exact) {
    return pathname === itemPath;
  }

  return pathname === itemPath || pathname.startsWith(`${itemPath}/`);
}

export function getVisibleNavigationItems(
  workspace: AppWorkspaceId,
  permissions: string[] = [],
  options: { includeWorkspaceHome?: boolean } = {},
): AppNavItem[] {
  const includeWorkspaceHome = options.includeWorkspaceHome ?? (workspace === "support" || workspace === "management");
  return sortByOrder(
    appNavigation.filter(
      (item) =>
        item.workspace === workspace &&
        !item.hidden &&
        canShowItem(item, permissions) &&
        (includeWorkspaceHome || !item.isWorkspaceHome),
    ),
  );
}

export function getVisibleNavigationDomains(
  workspace: AppWorkspaceId,
  permissions: string[] = [],
): VisibleNavigationDomain[] {
  const visibleItems = getVisibleNavigationItems(workspace, permissions, { includeWorkspaceHome: workspace === "management" });
  return sortByOrder(appNavigationDomains.filter((domain) => domain.workspace === workspace))
    .map((domain) => ({
      ...domain,
      items: sortByOrder(visibleItems.filter((item) => item.domainId === domain.id)),
    }))
    .filter((domain) => domain.items.length > 0);
}

export function getActiveNavItem(path: string, permissions?: string[]): AppNavItem | null {
  const workspace = getActiveWorkspace(path);
  if (!workspace) {
    return null;
  }

  const items =
    permissions === undefined
      ? sortByOrder(appNavigation.filter((item) => item.workspace === workspace))
      : sortByOrder(appNavigation.filter((item) => item.workspace === workspace && canShowItem(item, permissions)));

  return [...items].reverse().find((item) => isNavItemActive(item, path)) ?? null;
}

export function getActiveNavigationDomain(
  path: string,
  permissions: string[] = [],
): VisibleNavigationDomain | null {
  const activeItem = getActiveNavItem(path, permissions);
  if (!activeItem || (activeItem.isWorkspaceHome && activeItem.workspace !== "management")) {
    return null;
  }

  return getVisibleNavigationDomains(activeItem.workspace, permissions).find((domain) => domain.id === activeItem.domainId) ?? null;
}

export function findFirstVisibleDomainItem(domainId: AppDomainId, permissions: string[] = []): AppNavItem | null {
  const domain = appNavigationDomains.find((item) => item.id === domainId);
  if (!domain) {
    return null;
  }

  return (
    getVisibleNavigationItems(domain.workspace, permissions, { includeWorkspaceHome: false }).find(
      (item) => item.domainId === domainId,
    ) ?? null
  );
}

export function canAccessNavigationPath(path: string, permissions: string[] = []): boolean {
  const workspace = getActiveWorkspace(path);
  if (!workspace) {
    return false;
  }

  if (normalizePath(path) === ADMIN_HOME_PATH || normalizePath(path) === SUPPORT_HOME_PATH || normalizePath(path) === REQUESTER_HOME_PATH) {
    return true;
  }

  return appNavigation.some((item) =>
    item.workspace === workspace && canShowItem(item, permissions) && isNavItemActive(item, path),
  );
}

export function getWorkspaceLabel(pathname: string) {
  const workspace = getActiveWorkspace(pathname);
  if (workspace === "admin") {
    return "Администрирование";
  }
  if (workspace === "management") {
    return "Руководитель";
  }
  if (workspace === "requester") {
    return "Кабинет пользователя";
  }
  return "Поддержка";
}

export function getSearchPlaceholder(pathname: string) {
  const activeItem = getActiveNavItem(pathname);

  if (activeItem?.domainId === "catalog-intake") {
    return "Поиск по услугам, формам и политикам";
  }

  if (isAdminRoute(pathname)) {
    return "Поиск по разделам администрирования";
  }

  if (getActiveWorkspace(pathname) === "requester") {
    return "Поиск по обращениям";
  }

  return "Поиск по тикетам, клиентам и тегам";
}
