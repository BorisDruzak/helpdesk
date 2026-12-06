import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "../../components/ui/button";
import { requireToolRunPermission } from "../auth/permissions";
import { useSession } from "../auth/session-provider";
import { activeStatus, STATUS_LABELS, type ToolStatus } from "../endpoint-tools/types";
import { listTicketDiagnosticCapabilities, runTicketDiagnosticCapability, type VpnDiagnosticWorkflow } from "./api";
import { clearEndpointRunKey, pendingEndpointRunKey } from "./endpoint-run-intent";

const VPN_ENDPOINT_CAPABILITY = "endpoint.context.diagnostic.collect";

const routeMessages = {
  pending: "Ожидает запуска.",
  running: "Проверяем маршрут.",
  failed: "Не удалось выполнить проверку UI_VPN.",
  unavailable: "Проверка UI_VPN недоступна.",
  route_found: "Маршрут найден.",
  no_route: "Маршрут отсутствует.",
};

const endpointMessages: Record<string, string> = {
  available: "Компьютер доступен для проверки.",
  mapping_missing: "Привяжите подтверждённый компьютер к заявке.",
  agent_offline: "Endpoint Agent на привязанном компьютере не в сети.",
  permission_denied: "Для запуска нужны права оператора.",
};

export function vpnWorkflowIsActive(workflow: VpnDiagnosticWorkflow | undefined): boolean {
  return workflow?.route.status === "pending" || workflow?.route.status === "running" ||
    activeStatus(workflow?.endpoint_operation?.status as ToolStatus | undefined);
}

export function VpnDiagnosticWorkflowPanel({ ticketId, workflow }: { ticketId: string; workflow: VpnDiagnosticWorkflow }) {
  const { session } = useSession();
  const account = session?.user_login ?? "";
  const client = useQueryClient();
  const capabilitiesKey = ["ticket-diagnostics-capabilities", ticketId, account] as const;
  const capabilities = useQuery({
    queryKey: capabilitiesKey,
    queryFn: () => listTicketDiagnosticCapabilities(ticketId),
    enabled: Boolean(account),
    retry: false,
  });
  const endpoint = capabilities.data?.find(capability =>
    capability.id === VPN_ENDPOINT_CAPABILITY && capability.provider_id === "endpoint_platform");
  const runAccess = requireToolRunPermission(session, endpoint?.risk_level);
  const operation = workflow.endpoint_operation;
  const operationActive = activeStatus(operation?.status as ToolStatus | undefined);
  const refresh = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ["ticket-diagnostics-overview", ticketId, account] }),
      client.invalidateQueries({ queryKey: capabilitiesKey }),
      client.invalidateQueries({ queryKey: ["ticket-diagnostics-evidence", ticketId] }),
      client.invalidateQueries({ queryKey: ["ticket-diagnostics-sessions", ticketId] }),
    ]);
  };
  const run = useMutation({
    mutationFn: async () => {
      const key = pendingEndpointRunKey(account, ticketId);
      const result = await runTicketDiagnosticCapability(ticketId, VPN_ENDPOINT_CAPABILITY, { params: {}, idempotency_key: key });
      if (result.operation_id) clearEndpointRunKey(account, ticketId, key);
    },
    onSettled: refresh,
  });
  const canRun = runAccess.allowed && endpoint?.actions.includes("run") && !operationActive;
  const endpointDescription = capabilities.isPending
    ? "Проверяем доступность компьютера."
    : endpointMessages[endpoint?.readiness ?? ""] ?? "Проверка через Endpoint Agent недоступна.";

  return (
    <section aria-label="Диагностика подключения к VPN" className="space-y-3 rounded-xl border border-border bg-white p-4">
      <h2 className="font-semibold text-slate-950">Диагностика подключения к VPN</h2>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h3 className="text-sm font-medium">Маршрут с сервера UI_VPN</h3>
          <p role="status" className="text-sm text-slate-600">{workflow.route.summary ?? routeMessages[workflow.route.status]}</p>
        </div>
        <div>
          <h3 className="text-sm font-medium">Компьютер заявителя</h3>
          <p role="status" className="text-sm text-slate-600">{endpointDescription}</p>
          {operation && <p role="status" className="text-sm text-slate-700">
            {STATUS_LABELS[operation.status as ToolStatus] ?? "Состояние проверки неизвестно."}
          </p>}
          {operation?.result_available && <p className="text-sm text-emerald-700">Результат сохранён в заявке.</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" disabled={!canRun || run.isPending || capabilities.isError} onClick={() => run.mutate()}>
            {run.isPending ? "Отправляем…" : "Проверить через Endpoint Agent"}
          </Button>
          <Button size="sm" variant="outline" onClick={() => void refresh()}>Обновить состояния</Button>
        </div>
      </div>
      {run.isError && <p role="alert" className="text-sm text-rose-700">Не удалось подтвердить запуск. Обновите состояние или повторите запрос.</p>}
    </section>
  );
}
