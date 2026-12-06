type InventoryEmployee = {
  inventory_person_id: string;
  full_name: string;
  department: string;
  has_agent: boolean;
};

export async function requestAdminInventory<T>(url: string, fallback: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(url, { credentials: "same-origin", cache: "no-store", ...init });
  const payload = await response.json().catch(() => null);
  if (!response.ok || payload?.status !== "success" || !payload.data) {
    throw new Error(typeof payload?.error === "string" ? payload.error : fallback);
  }
  return payload.data as T;
}

export function searchAdminInventoryEmployees(query: string, signal: AbortSignal) {
  return requestAdminInventory<{ people: InventoryEmployee[]; refine: boolean }>(
    "/api/web/admin/registry/inventory-people/search",
    "Не удалось найти сотрудника в инвентаризации.",
    { signal, method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ query }) },
  );
}
