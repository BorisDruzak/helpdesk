import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, cleanup } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { AppTopbar } from "./app-topbar";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("keeps staff workspace switching and profile/logout available in the calm requester header", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ status: "ok", unread_count: 1 }), { headers: { "Content-Type": "application/json" } })));
  const onLogout = vi.fn(); const onWorkspaceChange = vi.fn();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = render(<MemoryRouter initialEntries={["/app/requester"]}><QueryClientProvider client={client}>
    <AppTopbar onLogout={onLogout} onWorkspaceChange={onWorkspaceChange} searchPlaceholder="Поиск" userLogin="employee" userRoleLabel="Пользователь" workspaceValue="requester" workspaceOptions={[{ label: "Кабинет пользователя", value: "requester" }, { label: "Поддержка", value: "support" }]} />
  </QueryClientProvider></MemoryRouter>);
  fireEvent.change(screen.getByRole("combobox", { name: "Рабочая зона" }), { target: { value: "support" } });
  expect(onWorkspaceChange).toHaveBeenCalledOnce();
  expect(screen.queryByRole("searchbox")).not.toBeInTheDocument();
  fireEvent.click(screen.getByLabelText("Меню профиля"));
  expect(screen.getByRole("link", { name: "Мой профиль" })).toHaveAttribute("href", "/app/requester/profile");
  fireEvent.click(screen.getByRole("button", { name: "Выйти" }));
  expect(onLogout).toHaveBeenCalledOnce();
  view.unmount(); client.clear();
});

it("keeps ticket notifications without polling retired agent enrollment routes", async () => {
  const requested: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: string) => {
    requested.push(String(input));
    return new Response(JSON.stringify({ status: "ok", unread_count: 2 }), {
      status: 200, headers: { "Content-Type": "application/json" },
    });
  }));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const props = {
    onLogout: vi.fn(), onWorkspaceChange: vi.fn(), searchPlaceholder: "Поиск",
    userLogin: "synthetic-admin", userRoleLabel: "Администратор",
    workspaceOptions: [{ label: "Администрирование", value: "admin" }], workspaceValue: "admin",
  };
  const view = render(<MemoryRouter initialEntries={["/app/admin/tech"]}>
    <QueryClientProvider client={client}><AppTopbar {...props} /></QueryClientProvider>
  </MemoryRouter>);
  await waitFor(() => expect(requested).toContain("/api/web/notifications/unread_count"));
  fireEvent.click(screen.getByRole("button", { name: "Уведомления" }));
  await screen.findByRole("heading", { name: "Уведомления" });
  await waitFor(() => expect(requested).toContain("/api/web/notifications?limit=30&unread_only=true"));
  expect(requested).not.toContain("/api/web/admin/connection_requests");
  expect(requested).not.toContain("/api/web/session/vk-teams/link");
  view.unmount(); client.clear();
});

it("shows the linked VK Teams account in the requester header and reacts to disconnect", async () => {
  vi.stubGlobal("fetch", vi.fn(async (input: string) => new Response(JSON.stringify(
    String(input).endsWith("/vk-teams/link")
      ? { status: "success", data: { enabled: true, connected: true } }
      : { status: "ok", unread_count: 0 },
  ), { headers: { "Content-Type": "application/json" } })));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = render(<MemoryRouter><QueryClientProvider client={client}>
    <AppTopbar onLogout={vi.fn()} onWorkspaceChange={vi.fn()} searchPlaceholder="Поиск"
      userLogin="linked-user" userRoleLabel="Пользователь" workspaceValue="requester"
      workspaceOptions={[]} vkTeamsAvailable />
  </QueryClientProvider></MemoryRouter>);
  expect(await screen.findByRole("link", { name: "VK Teams подключён" })).toHaveAttribute("href", "/app/requester/profile");
  client.setQueryData(["requester", "vk-teams-link"], { enabled: true, connected: false });
  await waitFor(() => expect(screen.queryByRole("link", { name: "VK Teams подключён" })).not.toBeInTheDocument());
  view.unmount(); client.clear();
});
