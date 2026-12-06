import { Link, useSearchParams } from "react-router-dom";
import type { AdminRegistryPayload } from "../admin/api";
import { ENDPOINT_CONSOLE_URL } from "../admin/endpoint-console";
import { relationshipTypeLabel } from "../admin/registry/registry-utils";

type Props = {
  personId: string;
  registry: Pick<AdminRegistryPayload, "active_bindings" | "assets">;
};

export function UserDevicesPanel({ personId, registry }: Props) {
  const [params] = useSearchParams();
  const selectedIds = params.getAll("device");
  const selected = selectedIds[0];
  const bindings = new Map<string, { assetId: string | null; hostname?: string | null; relationships: Set<string> }>();
  const assets = new Map(registry.assets.map((asset) => [asset.id, asset]));
  const deviceAssets = new Map(registry.assets.filter((asset) => asset.device_id).map((asset) => [asset.device_id, asset]));
  for (const binding of registry.active_bindings ?? []) {
    if (binding.person_id !== personId || binding.status !== "active") continue;
    const item = bindings.get(binding.device_id) ?? {
      assetId: binding.asset_id, hostname: binding.hostname, relationships: new Set<string>(),
    };
    item.relationships.add(binding.relationship_type);
    bindings.set(binding.device_id, item);
  }
  const devices = Array.from(bindings, ([id, binding]) => {
    const asset = (binding.assetId ? assets.get(binding.assetId) : undefined) ?? deviceAssets.get(id);
    return {
      id,
      label: asset?.hostname || asset?.name || binding.hostname || id,
      inventory: asset?.inventory_number,
      relationships: Array.from(binding.relationships, relationshipTypeLabel).join(", "),
    };
  });
  const active = selectedIds.length === 1 ? devices.find(({ id }) => id === selected) : undefined;
  const deviceLink = (device?: string) => {
    const search = new URLSearchParams({ person: personId, card_tab: "devices" });
    if (device) search.set("device", device);
    return `?${search}`;
  };
  const linkStyle = "font-medium text-brand-700 underline underline-offset-4";

  return <section className="space-y-4" aria-label="Закреплённые устройства">
    <header className="flex flex-wrap items-center justify-between gap-3">
      {active ? <Link className={linkStyle} to={deviceLink()}>← Закреплённые устройства</Link>
        : <h3 className="font-semibold">Закреплённые устройства</h3>}
      <a className={linkStyle} href={ENDPOINT_CONSOLE_URL} target="_blank" rel="noreferrer">Открыть Endpoint Console</a>
    </header>
    {selectedIds.length > 0 && !active ? <p role="alert" className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
      У этого пользователя нет активной привязки к выбранному устройству.
    </p> : null}
    {active ? <div className="space-y-3 rounded-xl border border-border p-4">
      <h3 className="break-words text-lg font-semibold">{active.label}</h3>
      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        <div><dt className="text-slate-500">Привязка</dt><dd>{active.relationships}</dd></div>
        <div><dt className="text-slate-500">Инвентарный номер</dt><dd>{active.inventory || "Не указан"}</dd></div>
      </dl>
    </div> : devices.length ? <ul className="divide-y divide-border rounded-xl border border-border">
      {devices.map((device) => <li className="flex flex-wrap items-center justify-between gap-2 p-3 text-sm" key={device.id}>
        <Link className={`${linkStyle} break-all`} to={deviceLink(device.id)}>{device.label}</Link>
        <span className="text-slate-600">{device.relationships}</span>
      </li>)}
    </ul> : <p className="text-sm text-slate-500">У пользователя нет закреплённых устройств.</p>}
  </section>;
}
