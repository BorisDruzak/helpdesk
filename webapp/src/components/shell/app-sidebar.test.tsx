import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AppSidebar } from "./app-sidebar";

const fullPermissions = [
  "ticket.queue.view",
  "workspace.support.view",
  "settings.view",
  "admin.access.view",
  "admin.forms.view",
  "admin.inventory.view",
  "admin.modules.view",
  "admin.observer.view",
  "admin.playbooks.view",
  "admin.registry.view",
];

describe("AppSidebar", () => {
  it("opens an unpinned navigation for keyboard focus and closes its preview with Escape",()=>{
    render(<MemoryRouter initialEntries={["/app/tickets"]}><AppSidebar autoHide pinned={false} showCollapseToggle hasAdminAccess={false} hasSupportAccess permissions={fullPermissions} /></MemoryRouter>);
    const navigation=screen.getByTestId("support-navigation");
    act(()=>screen.getByRole("link",{name:"Очередь обращений"}).focus());
    expect(navigation).toHaveAttribute("data-expanded","true");
    fireEvent.keyDown(navigation,{key:"Escape"});
    expect(navigation).toHaveAttribute("data-expanded","false");
    expect(screen.getByRole("button",{name:"Развернуть или свернуть меню"})).toHaveAttribute("aria-expanded","false");
    fireEvent.click(screen.getByRole("button",{name:"Развернуть или свернуть меню"}));
    expect(navigation).toHaveAttribute("data-expanded","true");
  });

  it("shows admin navigation items only when the session has matching permissions", () => {
    const { rerender } = render(
      <MemoryRouter initialEntries={["/app/admin"]}>
        <AppSidebar hasAdminAccess hasSupportAccess={false} permissions={[]} />
      </MemoryRouter>,
    );

    expect(screen.queryByRole("link", { name: "Пользователи" })).not.toBeInTheDocument();
    expect(screen.queryByText("Модули")).not.toBeInTheDocument();
    expect(screen.queryByText("Конструктор форм")).not.toBeInTheDocument();

    rerender(
      <MemoryRouter initialEntries={["/app/admin"]}>
        <AppSidebar
          hasAdminAccess
          hasSupportAccess={false}
          permissions={["admin.access.view", "admin.modules.view"]}
        />
      </MemoryRouter>,
    );

    expect(screen.getByRole("button", { name: /^Услуги$/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Техническая поддержка$/ })).toBeInTheDocument();
    expect(screen.queryByText("Конструктор форм")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Услуги$/ }));
    fireEvent.click(screen.getByRole("button", { name: /^Техническая поддержка$/ }));

    expect(screen.getByRole("link", { name: "Пользователи" })).toHaveAttribute("href", "/app/admin/users");
    expect(screen.queryByRole("link", { name: "Доступ" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Возможности/ })).toBeInTheDocument();
  });

  it("shows only support navigation while the active route belongs to support", () => {
    render(
      <MemoryRouter initialEntries={["/app/support"]}>
        <AppSidebar hasAdminAccess hasSupportAccess permissions={fullPermissions} />
      </MemoryRouter>,
    );

    expect(screen.getByRole("link", { name: /Очередь обращений/ })).toHaveAttribute("href", "/app/tickets");
    expect(screen.queryByRole("link", { name: /Расширенный центр/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Тикеты/ })).not.toBeInTheDocument();
    expect(screen.queryByText("Устройства")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Устройства/ })).not.toBeInTheDocument();
  });

  it("groups admin navigation by domains and expands the active domain", () => {
    render(
      <MemoryRouter initialEntries={["/app/admin/settings/observer?status=failed"]}>
        <AppSidebar hasAdminAccess hasSupportAccess permissions={fullPermissions} />
      </MemoryRouter>,
    );

    expect(screen.queryByRole("link", { name: /Тикеты/ })).not.toBeInTheDocument();

    const settingsGroup = screen.getByRole("button", { name: /^Настройки$/ });
    expect(settingsGroup).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("link", { name: /^Журнал Observer$/ })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("button", { name: /^Услуги$/ })).toBeInTheDocument();
  });

  it("allows collapsing the active admin domain after it was auto-expanded", () => {
    render(
      <MemoryRouter initialEntries={["/app/admin/registry"]}>
        <AppSidebar hasAdminAccess hasSupportAccess permissions={fullPermissions} />
      </MemoryRouter>,
    );

    const systemGroup = screen.getByRole("button", { name: /^Техническая поддержка$/ });
    expect(systemGroup).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("link", { name: /Реестры/ })).toHaveAttribute("aria-current", "page");

    fireEvent.click(systemGroup);

    expect(systemGroup).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("link", { name: /Реестры/ })).not.toBeInTheDocument();
  });

  it("hides admin groups that have no visible children", () => {
    render(
      <MemoryRouter initialEntries={["/app/admin/access"]}>
        <AppSidebar hasAdminAccess hasSupportAccess={false} permissions={["admin.access.view"]} />
      </MemoryRouter>,
    );

    expect(screen.queryByRole("button", { name: /Устройства/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Техническая поддержка$/ })).toHaveAttribute("aria-expanded", "true");
    const users = screen.getByRole("link", { name: "Пользователи" });
    expect(users).toHaveAttribute("href", "/app/admin/users");
    expect(users).toHaveAttribute("aria-current", "page");
    expect(screen.queryByRole("link", { name: "Доступ" })).not.toBeInTheDocument();
  });

  it("keeps collapsed admin sidebar accessible through labels and titles", () => {
    render(
      <MemoryRouter initialEntries={["/app/admin/capabilities"]}>
        <AppSidebar collapsed hasAdminAccess hasSupportAccess={false} permissions={fullPermissions} />
      </MemoryRouter>,
    );

    expect(screen.getByRole("button", { name: /^Услуги$/ })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("link", { name: /Возможности/ })).toHaveAttribute("title", expect.stringContaining("Возможности"));
  });

  it("collapses after expanded admin navigation and expands before using collapsed icons", () => {
    const handleCollapsedChange = vi.fn();
    const handleNavigate = vi.fn();
    const { rerender } = render(
      <MemoryRouter initialEntries={["/app/admin/capabilities"]}>
        <AppSidebar
          hasAdminAccess
          hasSupportAccess={false}
          onCollapsedChange={handleCollapsedChange}
          onNavigate={handleNavigate}
          permissions={fullPermissions}
          showCollapseToggle
        />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole("link", { name: /Возможности/ }));
    expect(handleNavigate).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Свернуть меню" }));
    expect(handleCollapsedChange).toHaveBeenCalledWith(true);

    handleCollapsedChange.mockClear();
    handleNavigate.mockClear();
    rerender(
      <MemoryRouter initialEntries={["/app/admin/capabilities"]}>
        <AppSidebar
          collapsed
          hasAdminAccess
          hasSupportAccess={false}
          onCollapsedChange={handleCollapsedChange}
          onNavigate={handleNavigate}
          permissions={fullPermissions}
          showCollapseToggle
        />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole("link", { name: /Возможности/ }));
    expect(handleCollapsedChange).toHaveBeenCalledWith(false);
    expect(handleNavigate).not.toHaveBeenCalled();
  });
});
