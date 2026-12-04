import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Button } from "../../../components/ui/button";
import { Input } from "../../../components/ui/input";
import { SearchableSelect } from "../../../components/ui/searchable-select";
import { fetchRegistrationOptions, type RegistrationOptions } from "../../auth/requester-registration";
import { requestAdminInventory, searchAdminInventoryEmployees } from "../../inventory/admin-inventory-api";

type IssuedInvitation = { code: string; expires_at: string; full_name: string };

export function InventoryInvitationAdmin({ onBusyChange }: { onBusyChange: (busy: boolean) => void }) {
  const [options, setOptions] = useState<RegistrationOptions | null>(null);
  const [employeeName, setEmployeeName] = useState("");
  const [submittedName, setSubmittedName] = useState("");
  const [inventoryId, setInventoryId] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [reason, setReason] = useState("");
  const [issued, setIssued] = useState<IssuedInvitation | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setLocalBusy] = useState(false);
  const matches = useQuery({
    queryKey: ["inventory-invitation-people", submittedName],
    queryFn: ({ signal }) => searchAdminInventoryEmployees(submittedName, signal),
    enabled: Boolean(submittedName),
    gcTime: 0,
    retry: false,
  });
  const people = employeeName.trim() === submittedName ? matches.data?.people ?? [] : [];
  const selected = !matches.isError && !matches.isFetching && people.some((person) => person.inventory_person_id === inventoryId);
  const canSubmit = selected && Boolean(reason.trim()) && !busy;

  function setBusy(value: boolean) {
    setLocalBusy(value);
    onBusyChange(value);
  }

  async function loadDepartments() {
    if (busy) return;
    setError("");
    setBusy(true);
    try {
      setOptions(await fetchRegistrationOptions());
    } catch {
      setError("Не удалось загрузить отделы.");
    } finally {
      setBusy(false);
    }
  }

  function search(event: FormEvent) {
    event.preventDefault();
    const name = employeeName.trim();
    if (!name || busy) return;
    setInventoryId("");
    if (submittedName === name) void matches.refetch();
    else setSubmittedName(name);
  }

  async function issue(event: FormEvent) {
    event.preventDefault();
    if (!canSubmit || !departmentId) return;
    setBusy(true);
    setError("");
    setNotice("");
    setIssued(null);
    try {
      setIssued(await requestAdminInventory<IssuedInvitation>(
        "/api/web/admin/registry/inventory-invitations",
        "Не удалось выдать приглашение.",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ inventory_person_id: inventoryId, department_id: departmentId, reason: reason.trim() }),
        },
      ));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Не удалось выдать приглашение.");
    } finally {
      setBusy(false);
    }
  }

  async function revoke() {
    if (!canSubmit) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const { revoked } = await requestAdminInventory<{ revoked: boolean }>(
        `/api/web/admin/registry/inventory-invitations/${encodeURIComponent(inventoryId)}`,
        "Не удалось отозвать приглашение.",
        {
          method: "DELETE",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ reason: reason.trim() }),
        },
      );
      setIssued(null);
      setNotice(revoked ? "Приглашение отозвано." : "Действующего приглашения нет.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Не удалось отозвать приглашение.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mt-4 space-y-3 text-sm" aria-label="Приглашение сотрудника из инвентаризации">
      {!options ? (
        <Button type="button" variant="outline" disabled={busy} onClick={() => void loadDepartments()}>
          Подготовить приглашение
        </Button>
      ) : (
        <>
          <form className="flex flex-wrap items-end gap-2" onSubmit={search}>
            <label className="grid min-w-0 flex-1 gap-1">
              Имя или фамилия в инвентаризации
              <Input value={employeeName} maxLength={120} required disabled={busy} onChange={(event) => {
                setEmployeeName(event.target.value);
                setInventoryId("");
                setIssued(null);
                setNotice("");
              }} />
            </label>
            <Button type="submit" size="sm" variant="outline" disabled={!employeeName.trim() || matches.isFetching || busy}>Найти</Button>
          </form>
          {matches.isFetching ? <p role="status">Ищем сотрудника…</p> : null}
          {matches.isError ? <p role="alert" className="text-rose-700">{matches.error.message}</p> : null}
          {matches.isSuccess && employeeName.trim() === submittedName && !people.length ? <p>Сотрудники не найдены.</p> : null}
          {matches.data?.refine ? <p>Уточните ФИО, если нужной записи нет в результатах.</p> : null}
          {people.length ? (
            <form onSubmit={(event) => void issue(event)}>
              <fieldset disabled={busy} className="space-y-3">
                <fieldset className="space-y-1">
                  <legend className="font-semibold">Сотрудник</legend>
                  {people.map((person) => (
                    <label className="flex items-start gap-2 rounded-md border border-border p-2" key={person.inventory_person_id}>
                      <input type="radio" name="invitation-employee" className="mt-1 shrink-0" checked={inventoryId === person.inventory_person_id} onChange={() => {
                        setInventoryId(person.inventory_person_id);
                        setIssued(null);
                        setNotice("");
                      }} />
                      <span className="min-w-0 break-words">
                        {person.full_name} · {person.department || "Отдел не указан"}
                        {people.some((other) => other !== person && other.full_name === person.full_name && other.department === person.department) ? (
                          <span className="block text-slate-500">ID карточки {person.inventory_person_id}</span>
                        ) : null}
                      </span>
                    </label>
                  ))}
                </fieldset>
                <SearchableSelect label="Отдел Helpdesk" required value={departmentId} options={options.departments} onChange={setDepartmentId} />
                <label className="block space-y-1 text-sm font-medium">
                  Основание
                  <Input required maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} />
                </label>
                <div className="flex flex-wrap gap-2">
                  <Button type="submit" disabled={!canSubmit || !departmentId}>Выдать код</Button>
                  <Button type="button" variant="outline" disabled={!canSubmit} onClick={() => void revoke()}>
                    Отозвать приглашение
                  </Button>
                </div>
              </fieldset>
            </form>
          ) : null}
        </>
      )}
      {error ? <p role="alert" className="mt-3 text-sm text-rose-700">{error}</p> : null}
      {notice ? <p className="mt-3 text-sm" role="status">{notice}</p> : null}
      {issued ? <div className="mt-3 space-y-2" role="status">
        <p>Приглашение для {issued.full_name}. Действует до {new Date(issued.expires_at).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" })}.</p>
        <label className="block space-y-1 text-sm font-medium">Одноразовый код
          <Input readOnly value={issued.code} onFocus={(event) => event.target.select()} />
        </label>
      </div> : null}
    </section>
  );
}
