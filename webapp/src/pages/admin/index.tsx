import { useQuery } from "@tanstack/react-query";
import { Activity, Cpu, HardDrive, MemoryStick, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "../../components/ui/button";
import { PageHeading } from "../../components/ui/page-heading";

type Usage = { used_bytes: number; total_bytes: number };
type SystemStatus = {
  generated_at: string;
  resources: { cpu_count: number | null; load: [number, number, number] | null; memory: Usage | null; disk: Usage | null };
  services: { helpdesk: string; postgresql: string; observer: string };
};

const serviceLabels: Record<string, string> = {
  ok: "Работает", healthy: "Работает", running: "Работает", degraded: "Есть сбои",
  down: "Недоступен", unavailable: "Недоступен", disabled: "Выключен", unknown: "Нет данных",
};
const loadNumber = new Intl.NumberFormat("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const storageNumber = new Intl.NumberFormat("ru-RU", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

async function fetchSystemStatus(signal: AbortSignal): Promise<SystemStatus> {
  const response = await fetch("/api/web/admin/tech/status", { credentials: "same-origin", signal });
  if (!response.ok) throw new Error("Состояние системы временно недоступно");
  return response.json();
}

function UsageValue({ usage, label }: { usage: Usage | null; label: string }) {
  if (!usage) return <p className="text-sm text-slate-500">Не измеряется</p>;
  const gib = (bytes: number) => storageNumber.format(bytes / 2 ** 30);
  const percent = Math.round(100 * usage.used_bytes / usage.total_bytes);
  return <>
    <p className="text-lg font-semibold">{gib(usage.used_bytes)} из {gib(usage.total_bytes)} ГиБ</p>
    <meter className="mt-2 block h-3 w-full accent-brand-600" aria-label={label} min={0} max={100} value={percent} />
  </>;
}

export function AdminCenterPage() {
  const status = useQuery({
    queryKey: ["admin-system-status"],
    queryFn: ({ signal }) => fetchSystemStatus(signal),
    refetchInterval: 30_000,
    retry: false,
  });
  const { resources, services, generated_at: generatedAt } = status.data ?? {};

  return (
    <section className="mx-auto max-w-6xl space-y-6">
      <PageHeading eyebrow="Администрирование" title="Состояние системы"
        description="Ресурсы сервера Helpdesk и доступность его основных служб."
        actions={<Button variant="outline" disabled={status.isFetching} onClick={() => void status.refetch()}
          leadingIcon={<RefreshCw className="h-4 w-4" />}>Обновить</Button>} />
      {status.isPending ? <p role="status" className="text-sm text-slate-600">Загружаем состояние системы…</p> : null}
      {status.isError ? <p role="alert" className="rounded-panel border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
        Состояние системы временно недоступно.{status.data ? " Показаны последние полученные данные." : ""}
      </p> : null}
      {resources && services && generatedAt ? <>
        <div className="grid gap-3 md:grid-cols-3">
          <section className="space-y-2 rounded-panel border border-border bg-white p-5">
            <h2 className="flex items-center gap-2 text-sm font-medium"><Cpu aria-hidden="true" size={18} /> Нагрузка</h2>
            <p className="text-lg font-semibold">{resources.load?.map((value) => loadNumber.format(value)).join(" / ") ?? "Не измеряется"}</p>
            <p className="text-xs text-slate-500">Средняя за 1, 5 и 15 мин{resources.cpu_count ? ` · Логических CPU: ${resources.cpu_count}` : ""}</p>
          </section>
          <section className="space-y-2 rounded-panel border border-border bg-white p-5">
            <h2 className="flex items-center gap-2 text-sm font-medium"><MemoryStick aria-hidden="true" size={18} /> Оперативная память</h2>
            <UsageValue usage={resources.memory} label="Занято памяти, %" />
          </section>
          <section className="space-y-2 rounded-panel border border-border bg-white p-5">
            <h2 className="flex items-center gap-2 text-sm font-medium"><HardDrive aria-hidden="true" size={18} /> Диск приложения</h2>
            <UsageValue usage={resources.disk} label="Занято на диске, %" />
          </section>
        </div>
        <section className="rounded-panel border border-border bg-white">
          <h2 className="flex items-center gap-2 border-b border-border px-5 py-4 font-semibold">
            <Activity aria-hidden="true" size={18} /> Службы
          </h2>
          <dl className="divide-y divide-border">
            {([["Helpdesk", services.helpdesk], ["PostgreSQL", services.postgresql], ["Observer", services.observer]] as const).map(([label, state]) => (
              <div key={label} className="flex items-center justify-between gap-4 px-5 py-3 text-sm">
                <dt>{label}</dt>
                <dd className={["down", "degraded", "unavailable"].includes(state) ? "font-medium text-amber-800" : "text-slate-600"}>
                  {serviceLabels[state] ?? "Нет данных"}
                </dd>
              </div>
            ))}
          </dl>
        </section>
        <p className="text-xs text-slate-500">Последнее измерение <time dateTime={generatedAt}>{new Date(generatedAt).toLocaleString("ru-RU")}</time></p>
      </> : null}
      <nav className="flex flex-wrap gap-4 text-sm font-medium text-brand-700" aria-label="Техническая диагностика">
        <Link className="underline underline-offset-4" to="/app/admin/settings/tech">Техническая панель</Link>
        <Link className="underline underline-offset-4" to="/app/admin/settings/observer">Журнал Observer</Link>
      </nav>
    </section>
  );
}
