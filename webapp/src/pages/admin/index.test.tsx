import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { AdminCenterPage } from "./index";

vi.mock("../../features/auth/session-provider", () => ({
  useSession: () => ({ session: { actor_role: "admin", permissions: [] } }),
}));

function renderDashboard() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter><AdminCenterPage /></MemoryRouter></QueryClientProvider>);
}

afterEach(() => vi.unstubAllGlobals());

it("shows host measurements and distinguishes an unavailable dependency", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({
    generated_at: "2026-12-03T08:00:00+00:00",
    resources: {
      cpu_count: 4, load: [1.32, 0.6, 0.2],
      memory: { used_bytes: 1073741824, total_bytes: 2147483648 },
      disk: null,
    },
    services: { helpdesk: "ok", postgresql: "unavailable", observer: "unknown" },
  }))));
  renderDashboard();
  expect(screen.getByRole("heading", { name: "Состояние системы" })).toBeVisible();
  expect(await screen.findByText("1,32 / 0,60 / 0,20")).toBeVisible();
  expect(screen.getByText("1,0 из 2,0 ГиБ")).toBeVisible();
  expect(screen.getByText("Недоступен")).toBeVisible();
  expect(screen.getByText("Не измеряется")).toBeVisible();
});

it("shows an explicit read failure instead of zero resource usage", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 503 })));
  renderDashboard();
  expect(await screen.findByRole("alert")).toHaveTextContent("Состояние системы временно недоступно");
  expect(screen.queryByText("Оперативная память")).not.toBeInTheDocument();
});
