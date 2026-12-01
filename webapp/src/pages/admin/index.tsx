import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";

import { appNavigationDomains, findFirstVisibleDomainItem } from "../../app/navigation";
import koordinataEmblem from "../../assets/koordinata-white-gold.svg?no-inline";
import { useSession } from "../../features/auth/session-provider";
import "./admin-center.css";

const ADMIN_DOMAIN_ORDER = appNavigationDomains
  .filter((domain) => domain.workspace === "admin")
  .sort((left, right) => left.order - right.order);

export function AdminCenterPage() {
  const { session } = useSession();
  const permissions = session?.permissions ?? [];
  const cards = ADMIN_DOMAIN_ORDER.map((domain) => {
    const firstItem = findFirstVisibleDomainItem(domain.id, permissions);
    return firstItem ? { domain, firstItem } : null;
  }).filter(Boolean) as Array<{
    domain: (typeof ADMIN_DOMAIN_ORDER)[number];
    firstItem: NonNullable<ReturnType<typeof findFirstVisibleDomainItem>>;
  }>;

  return (
    <section aria-labelledby="admin-center-title" className="admin-center">
      <header className="admin-center__header">
        <div>
          <h1 id="admin-center-title">Центр администрирования</h1>
          <p>Устройства, каталог заявок, автоматизация и настройки службы поддержки.</p>
        </div>
        <img src={koordinataEmblem} width={320} height={260} alt="" />
      </header>

      {cards.length > 0 ? (
        <ul aria-label="Разделы администрирования" className="admin-center__cards">
          {cards.map(({ domain, firstItem }) => {
            const Icon = domain.icon;

            return (
              <li key={domain.id}>
                <Link className="admin-center__card" to={firstItem.to}>
                  <span className="admin-center__icon"><Icon aria-hidden="true" size={21} /></span>
                  <span className="admin-center__domain">{domain.label}</span>
                  <span className="admin-center__description">{domain.description}</span>
                  <span className="admin-center__destination">{firstItem.label}<ArrowRight aria-hidden="true" size={16} /></span>
                </Link>
              </li>
            );
          })}
        </ul>
      ) : (
        <div className="rounded-panel border border-dashed border-border bg-white px-5 py-6 text-sm text-slate-600">
          Для этой роли нет доступных разделов администрирования.
        </div>
      )}
    </section>
  );
}
