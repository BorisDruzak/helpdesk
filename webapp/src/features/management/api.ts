export type ManagementTicket = {
  id: string;
  code: string;
  title: string;
  status: string;
  status_label: string;
  queue: string | null;
  assignee: string | null;
  priority: string;
  created_at: string;
  updated_at: string;
  resolution_due_at: string | null;
  sla_breached: boolean;
};

type ProgressEvent = {
  id: number;
  type: string;
  at: string;
  from_status_label: string | null;
  to_status_label: string | null;
};

export type TicketProgress = { ticket: ManagementTicket; timeline: ProgressEvent[] };
type TicketQueue = { tickets: ManagementTicket[]; statuses: { value: string; label: string }[] };
type ServiceSummary = { code: string; title: string; status: "draft" | "published" };
type ManagementCatalog = {
  sections: { code: string; title: string }[];
  services: Array<ServiceSummary & { section: string }>;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/web/management${path}`, { credentials: "same-origin", ...init });
  const payload = response.headers.get("content-type")?.includes("application/json") ? await response.json() : null;
  if (!response.ok || payload?.status !== "success") {
    throw new Error(payload?.error || "Данные временно недоступны.");
  }
  return payload.data as T;
}

export function fetchManagementTickets(query: string, status: string) {
  return request<TicketQueue>(`/tickets?${new URLSearchParams({ q: query, status })}`);
}

export function fetchTicketProgress(ticketId: string) {
  return request<TicketProgress>(`/tickets/${encodeURIComponent(ticketId)}`);
}

export function fetchManagementCatalog() {
  return request<ManagementCatalog>("/services");
}

export function createManagementService(input: { request_id: string; service_code: string; title: string; description: string }) {
  return request<ServiceSummary>("/services", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
}
