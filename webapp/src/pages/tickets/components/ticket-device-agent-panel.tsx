import { ENDPOINT_CONSOLE_URL } from "../../../features/admin/endpoint-console";
import { EndpointAgentContext } from "../../../features/endpoint-tools/ticket-context-panel";
import { OperatorInventoryDevices } from "../../../features/inventory/operator-inventory-devices";
import type { SupportTicketDetailPayload, SupportTicketInventoryContext } from "../../../features/queues/api";
import type { SupportWorkspaceContext } from "../../../features/queues/support-workspace-model";
import { RegistryContext } from "../../../features/admin/endpoint-context-view";
import { ContextSnapshotContent } from "../../../features/admin/endpoint-profile-content";

type TicketDeviceAgentPanelProps = {
  ticketId?: string;
  deviceContext?: SupportWorkspaceContext["device"] | null;
  inventoryContext?: SupportTicketInventoryContext | null;
  deviceSnapshot?: SupportTicketDetailPayload["snapshot"]["device"] | null;
};

export function TicketDeviceAgentPanel({ ticketId, inventoryContext, deviceContext, deviceSnapshot }: TicketDeviceAgentPanelProps) {
  const context = inventoryContext?.context;
  const inventory = context?.snapshots.find((snapshot) => snapshot.profile === "inventory_v1");
  const device = context?.device;
  const displayName = device?.display_name ?? deviceSnapshot?.hostname ?? deviceContext?.hostname;
  const diagnostic = inventoryContext?.diagnostic_session;
  const historicalVersion = device && device.id === deviceSnapshot?.device_id && deviceSnapshot.agent_version && deviceSnapshot.last_seen_at
    ? { version: deviceSnapshot.agent_version, observedAt: deviceSnapshot.last_seen_at } : null;
  const hasDevice = Boolean(device || deviceSnapshot?.device_id || deviceContext?.id || diagnostic);
  const missingContext = inventoryContext?.status === "unmapped" ? "Нет подтверждённой привязки Endpoint"
    : inventoryContext?.status === "unavailable" ? "Контекст устройства временно недоступен"
    : !hasDevice ? "Устройство не указано. Обращение можно обработать без агента." : "Подробный контекст устройства пока не получен";
  return <section className="rounded-xl border border-white/10 p-4">
    <h3 className="text-base font-semibold">Устройство и агент</h3>
    {displayName ? <p className="mt-2 font-semibold">{displayName}</p> : null}
    {device?.retired_at ? <p className="mt-2 text-sm">Устройство выведено из эксплуатации</p> : null}
    <EndpointAgentContext diagnostic={diagnostic} contextLastSeen={device?.last_seen_at} historicalVersion={historicalVersion} />
    {deviceContext?.assetId ? <details className="mt-3 text-sm"><summary className="cursor-pointer">Привязка устройства</summary><p>{deviceContext.assetTypeLabel}</p><p>{deviceContext.assetId}</p></details> : null}
    {context ? <>
      {inventory ? <details className="mt-3"><summary className="cursor-pointer text-sm font-semibold">Характеристики устройства</summary><ContextSnapshotContent snapshot={inventory} /></details> : <p className="mt-3 text-sm text-slate-500">Характеристики устройства пока не получены.</p>}
      {inventoryContext?.registry ? <RegistryContext registry={inventoryContext.registry} /> : null}
    </> : <p className="mt-3 text-sm text-slate-500">{missingContext}</p>}
    {hasDevice ? <a className="mt-3 block underline" href={ENDPOINT_CONSOLE_URL} target="_blank" rel="noreferrer">Открыть Endpoint Console</a> : null}
    {ticketId ? <OperatorInventoryDevices ticketId={ticketId} /> : null}
  </section>;
}
