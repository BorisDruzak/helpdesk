import { useQuery } from "@tanstack/react-query";
import { NavLink, Outlet } from "react-router-dom";

import { ADMIN_INTEGRATIONS_PATH } from "../../app/navigation";
import { fetchSessionCapabilities } from "../../features/auth/api";
import { hasPermission } from "../../features/auth/permissions";
import { useSession } from "../../features/auth/session-provider";
import { AdminMailIntake } from "../../features/mail-intake/admin-mail-intake";
import { cn } from "../../shared/ui/cn";

const channels = [
  { path: "vk-teams", label: "VK Teams" },
  { path: "mail", label: "Почта" },
  { path: "mcp", label: "MCP", permission: "admin.observer.view" },
];

export function AdminIntegrationsLayout() {
  const { session } = useSession();
  return (
    <div className="space-y-5">
      <nav aria-label="Каналы интеграции" className="flex flex-wrap gap-2">
        {channels.filter(({ permission }) => !permission || hasPermission(session, permission)).map(({ path, label }) => (
          <NavLink
            className={({ isActive }) => cn(
              "rounded-pill border px-4 py-2 text-sm font-medium hover:bg-brand-50",
              isActive ? "border-brand-300 bg-brand-50 text-brand-800" : "border-border bg-white text-slate-700",
            )}
            key={path}
            to={`${ADMIN_INTEGRATIONS_PATH}/${path}`}
          >
            {label}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </div>
  );
}

export function AdminMailIntegrationPage() {
  const capabilities = useQuery({ queryKey: ["session-capabilities", "mail"], queryFn: fetchSessionCapabilities, retry: false });
  const configured = capabilities.data && "mail_recovery_enabled" in capabilities.data
    && capabilities.data.mail_recovery_enabled === true;

  return (
    <section className="space-y-4">
      <h1 className="font-display text-3xl font-semibold tracking-tight text-slate-950">Почта</h1>
      <AdminMailIntake />
      <section className="surface-panel space-y-3 p-4" aria-labelledby="mail-configuration">
        <h2 className="font-semibold" id="mail-configuration">Восстановление пароля по почте</h2>
        {capabilities.isPending ? <p role="status">Загружаем настройки канала…</p> : null}
        {capabilities.isError ? <p role="alert" className="text-sm text-rose-700">Не удалось проверить настройки почты.</p> : null}
        {capabilities.isSuccess ? (
          <p role="status" className="text-sm">{configured ? "Почтовое восстановление включено" : "Почтовое восстановление отключено"}</p>
        ) : null}
        <p className="text-sm text-slate-600">Параметры SMTP задаются на сервере Helpdesk.</p>
      </section>
    </section>
  );
}
