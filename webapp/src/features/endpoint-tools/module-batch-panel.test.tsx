import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ModuleBatchPanel, type DraftRecipe } from "./module-batch-panel";
import type { ModuleBatch, ToolRun } from "./types";

vi.mock("../auth/session-provider", () => ({
  useSession: () => ({status: "authenticated", session: {user_login: "operator"}}),
}));
afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});
const drafts: DraftRecipe[] = [
  {module_key: "helpdesk.dns", version: "1.0.0", title: "DNS", inputs: {target: "example.test"}},
  {module_key: "diagnostics.events.recent", version: "1.0.0", title: "События", inputs: {limit: 3}},
];
const runs = drafts.map(({module_key, version, inputs}, index): ToolRun => ({
  schema_version: "endpoint_tool_run_v1", ticket_id: "ticket", device_ref: "device", run_id: `run-${index}`,
  kind: "module", module_key, version, inputs, profile: null, status: index === 0 ? "failed" : "succeeded",
  remote_ref: `remote-${index}`, safe_result: null, error_code: null, batch_id: "group", created_at: "2026-12-04T10:00:00Z",
}));
const group: ModuleBatch = {
  schema_version: "endpoint_tool_module_batch_v1", ticket_id: "ticket", batch_id: "group", status: "partial", runs,
};
function response(data: unknown, status = 200) {
  return new Response(JSON.stringify({status: status === 200 ? "success" : "error", data}), {status});
}

function openGroup(openedBatchId: string | null, recipes: DraftRecipe[] = []) {
  const query = new QueryClient();
  const events = {onRemove: vi.fn(), onStart: vi.fn(), onAccepted: vi.fn(), onSelectRun: vi.fn()};
  render(<QueryClientProvider client={query}><ModuleBatchPanel ticketId="ticket" device="device" canRun
    recipes={recipes} tools={[]} openedBatchId={openedBatchId} {...events}/></QueryClientProvider>);
  return events;
}

it("launches one group and opens the successful child of a partial result", async () => {
  const fetcher = vi.fn(async () => response(group));
  vi.stubGlobal("fetch", fetcher);
  const events = openGroup(null, drafts);
  fireEvent.click(screen.getByRole("button", {name: "Убрать из группы: DNS"}));
  expect(events.onRemove).toHaveBeenCalledWith(0);
  fireEvent.click(screen.getByRole("button", {name: "Запустить группу (2)"}));
  expect(events.onStart).toHaveBeenCalledOnce();
  expect(await screen.findByText("Частичный результат")).toBeVisible();
  expect(events.onAccepted).toHaveBeenCalledWith(drafts);
  expect(fetcher).toHaveBeenCalledWith(expect.stringMatching(/module-batches$/), expect.objectContaining({method: "POST"}));
  fireEvent.click(screen.getByRole("button", {name: /diagnostics.events.recent.*limit: 3.*Завершено/}));
  expect(events.onSelectRun).toHaveBeenCalledWith(runs[1]);
});

it("reuses the caller key and recipe body after an uncertain launch", async () => {
  const submitted: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
    if (init?.method !== "POST") return response(group);
    submitted.push(String(init.body));
    return submitted.length === 1 ? response(null, 503) : response(group);
  }));
  openGroup(null, drafts);
  const launch = screen.getByRole("button", {name: "Запустить группу (2)"});
  fireEvent.click(launch);
  await screen.findByRole("alert");
  fireEvent.click(launch);
  expect(await screen.findByText("Частичный результат")).toBeVisible();
  expect(submitted).toHaveLength(2);
  expect(submitted[1]).toBe(submitted[0]);
});

it("hides group results when access was revoked", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => response(null, 403)));
  openGroup("group");
  expect(await screen.findByRole("alert")).toHaveTextContent("Доступ к группе закрыт или устройство изменилось.");
});
