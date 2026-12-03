import { Link } from "react-router-dom";

import { ADMIN_HOME_PATH, getActiveNavigationDomain, getVisibleNavigationDomains } from "../../app/navigation";
import { cn } from "../../shared/ui/cn";

const itemClass = "rounded-panel border px-3 py-2 text-sm font-medium hover:bg-brand-50";
const activeClass = "border-brand-300 bg-brand-50 text-brand-800";
const inactiveClass = "border-border text-slate-700";

export function AdminMobileNavigation({ path, permissions }: { path: string; permissions: string[] }) {
  const domains = getVisibleNavigationDomains("admin", permissions);
  const activeDomain = getActiveNavigationDomain(path, permissions);
  const isHome = path === ADMIN_HOME_PATH || path === `${ADMIN_HOME_PATH}/`;

  return (
    <nav aria-label="Разделы администрирования" className="flex shrink-0 flex-wrap gap-2 border-b border-border bg-white px-3 py-2 lg:hidden">
      <Link aria-current={isHome ? "page" : undefined} className={cn(itemClass, isHome ? activeClass : inactiveClass)} to={ADMIN_HOME_PATH}>
        Состояние
      </Link>
      {domains.map(({ id, items, label }) => (
        <Link
          aria-current={activeDomain?.id === id ? "location" : undefined}
          className={cn(itemClass, activeDomain?.id === id ? activeClass : inactiveClass)}
          key={id}
          to={items[0].to}
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}
