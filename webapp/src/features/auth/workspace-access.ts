import {
  ADMIN_HOME_PATH,
  ADMIN_SETTINGS_PATH,
  REQUEST_STUDIO_PATH,
  REQUESTER_HOME_PATH,
  SUPPORT_HOME_PATH,
  canAccessNavigationPath,
  getActiveWorkspace,
  isWorkspacePath,
} from "../../app/navigation";
import type { WebSession } from "./api";
import { hasPermission } from "./permissions";
import { safeWorktimeContinuation } from "./worktime-navigation";

export type AppWorkspace = "support" | "admin" | "requester";
export { REQUEST_STUDIO_PATH };

type WorkspaceStorage = Pick<Storage, "getItem" | "setItem">;

const WORKSPACE_PATHS: Record<AppWorkspace, string> = {
  support: SUPPORT_HOME_PATH,
  admin: ADMIN_HOME_PATH,
  requester: REQUESTER_HOME_PATH
};

const WORKSPACE_HISTORY_KEYS: Record<AppWorkspace, string> = {
  support: "pc-client:last-support-path",
  admin: "pc-client:last-admin-path",
  requester: "pc-client:last-requester-path"
};

function isWorkspace(value: string | null | undefined): value is AppWorkspace {
  return value === "support" || value === "admin" || value === "requester";
}

function getBrowserStorage(): WorkspaceStorage | null {
  if (typeof window === "undefined") {
    return null;
  }

  return window.localStorage;
}

function normalizePath(path: string) {
  const withoutHash = path.split("#", 1)[0] ?? path;
  const withoutQuery = withoutHash.split("?", 1)[0] ?? withoutHash;
  if (withoutQuery.length > 1) {
    return withoutQuery.replace(/\/+$/, "");
  }
  return withoutQuery || "/";
}

function isRequesterProfileSetupPath(path: string) {
  return normalizePath(path) === "/app/requester/profile/setup";
}

export function getWorkspacePath(workspace: AppWorkspace): string {
  return WORKSPACE_PATHS[workspace];
}

export function resolveDefaultWorkspace(session: WebSession | null): AppWorkspace | null {
  if (isWorkspace(session?.default_workspace) && hasWorkspaceAccess(session, session.default_workspace)) {
    return session.default_workspace;
  }

  const availableWorkspaces = Array.isArray(session?.available_workspaces)
    ? session.available_workspaces
    : [];
  const fallbackWorkspace = availableWorkspaces.find(
    (workspace): workspace is AppWorkspace => isWorkspace(workspace) && hasWorkspaceAccess(session, workspace),
  );
  return fallbackWorkspace ?? null;
}

export function resolveDefaultWorkspacePath(session: WebSession | null): string | null {
  const workspace = resolveDefaultWorkspace(session);
  return workspace ? getWorkspacePath(workspace) : session?.actor_role === "auditor" ? REQUEST_STUDIO_PATH : null;
}

export function hasWorkspaceAccess(
  session: WebSession | null,
  workspace: AppWorkspace
): boolean {
  if (workspace === "admin" && session?.actor_role === "manager") return false;
  const availableWorkspaces = Array.isArray(session?.available_workspaces)
    ? session.available_workspaces
    : [];
  return availableWorkspaces.includes(workspace);
}

export function hasManagerStudioAccess(session: WebSession | null): boolean {
  return session?.actor_role === "manager" && hasWorkspaceAccess(session, "support") && hasPermission(session, "service.catalog.author");
}

export function managerServiceSettingsSections(session: WebSession | null): ("queues" | "routing")[] {
  if (session?.actor_role !== "manager" || !hasWorkspaceAccess(session, "support") || !hasPermission(session, "settings.view")) return [];
  const sections: ("queues" | "routing")[] = [];
  if (hasPermission(session, "settings.manage_queues")) sections.push("queues");
  if (hasPermission(session, "settings.manage_routing")) sections.push("routing");
  return sections;
}

function isStudioPath(path: string) {
  const pathname = normalizePath(path);
  return pathname === REQUEST_STUDIO_PATH || /^\/app\/admin\/request-template-studio\/services\/[^/]+$/.test(pathname);
}

function isManagerSupportSurface(path: string, session: WebSession | null) {
  return (isStudioPath(path) && hasManagerStudioAccess(session)) ||
    (normalizePath(path) === ADMIN_SETTINGS_PATH && Boolean(managerServiceSettingsSections(session).length));
}

export function resolveSessionWorkspace(path: string, session: WebSession | null): AppWorkspace | null {
  return isManagerSupportSurface(path, session) ? "support" : getActiveWorkspace(path);
}

export function resolveLegacyManagementPath(path: string): string | null {
  const pathname = normalizePath(path);
  if (!["/app/management", "/app/management/services", "/app/management/reports"].includes(pathname)) return null;
  const [unhashed, ...hashParts] = path.split("#");
  const hash = hashParts.length ? `#${hashParts.join("#")}` : "";
  const queryIndex = unhashed.indexOf("?");
  const params = new URLSearchParams(queryIndex < 0 ? "" : unhashed.slice(queryIndex + 1));
  let target = pathname === "/app/management/services" ? REQUEST_STUDIO_PATH :
    pathname === "/app/management/reports" ? "/app/reports" : "/app/tickets";
  if (pathname === "/app/management") {
    const tickets = params.getAll("ticket");
    if (tickets.length === 1 && /^[a-z0-9_-]+$/i.test(tickets[0])) target += `/${encodeURIComponent(tickets[0])}`;
    params.delete("ticket");
  }
  return target + (params.size ? `?${params}` : "") + hash;
}

export function resolveNextWorkspacePath(
  nextPath: string | null,
  session: WebSession | null
): string | null {
  if(safeWorktimeContinuation(nextPath) && resolveDefaultWorkspacePath(session))return nextPath;
  if (nextPath) nextPath = resolveLegacyManagementPath(nextPath) ?? nextPath;
  if (nextPath && isManagerSupportSurface(nextPath, session)) return nextPath;
  if (nextPath && session?.actor_role === "manager" && (
    normalizePath(nextPath) === "/app/support/approvals" || /^\/app\/tickets\/[^/]+\/passport\/print$/.test(normalizePath(nextPath))
  )) return resolveDefaultWorkspacePath(session);
  if (session?.actor_role === "auditor" && nextPath && normalizePath(nextPath) === REQUEST_STUDIO_PATH) {
    return nextPath;
  }
  if (nextPath && isRequesterProfileSetupPath(nextPath) && hasWorkspaceAccess(session, "requester")) {
    return nextPath;
  }

  if (nextPath) {
    const workspace = getActiveWorkspace(nextPath);
    if (workspace && hasWorkspaceAccess(session, workspace)) {
      return canAccessNavigationPath(nextPath, session?.permissions ?? []) ? nextPath : getWorkspacePath(workspace);
    }
  }

  return resolveDefaultWorkspacePath(session);
}

export function readWorkspaceHistoryPath(
  workspace: AppWorkspace,
  storage: WorkspaceStorage | null | undefined = getBrowserStorage()
): string | null {
  const value = storage?.getItem(WORKSPACE_HISTORY_KEYS[workspace]) ?? null;
  if (!value || !isWorkspacePath(value, workspace)) {
    return null;
  }

  return value;
}

export function writeWorkspaceHistoryPath(
  workspace: AppWorkspace,
  path: string,
  storage: WorkspaceStorage | null | undefined = getBrowserStorage()
): void {
  if (!storage || !isWorkspacePath(path, workspace)) {
    return;
  }

  storage.setItem(WORKSPACE_HISTORY_KEYS[workspace], path);
}

export function rememberWorkspacePath(
  path: string,
  session: WebSession | null,
  storage: WorkspaceStorage | null | undefined = getBrowserStorage()
): void {
  const workspace = getActiveWorkspace(path);
  if (!workspace || !hasWorkspaceAccess(session, workspace)) {
    return;
  }

  writeWorkspaceHistoryPath(workspace, path, storage);
}

export function resolveWorkspaceSwitchPath(
  workspace: AppWorkspace,
  session: WebSession | null,
  storage: WorkspaceStorage | null | undefined = getBrowserStorage()
): string | null {
  if (!hasWorkspaceAccess(session, workspace)) {
    return resolveDefaultWorkspacePath(session);
  }

  const storedPath = readWorkspaceHistoryPath(workspace, storage);
  if (storedPath && canAccessNavigationPath(storedPath, session?.permissions ?? [])) {
    return storedPath;
  }

  return getWorkspacePath(workspace);
}
